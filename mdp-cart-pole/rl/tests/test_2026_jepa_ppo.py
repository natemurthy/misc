"""
Tests for the 2026 JEPA + PPO solution: the shared agent interface, the pixel renderer
(against Gymnasium's own frames when it is installed), the frame history and the JEPA loss.
"""

import importlib

import numpy as np
import pytest

from interface_checks import AgentInterfaceTests, rollout

torch = pytest.importorskip("torch")
soln = importlib.import_module("2026_jepa_ppo.soln")


class TestInterface(AgentInterfaceTests):
    solution = "2026_jepa_ppo"

    @pytest.mark.slow
    def test_same_seed_same_training_trajectory(self):
        super().test_same_seed_same_training_trajectory()


def small_agent(**kwargs):
    return soln.Agent(seed=0, **{"batch_steps": 16, "minibatch": 8, "epochs": 1, **kwargs})


def encoder_change(agent):
    before = agent.snapshot()
    rollout(agent, n_steps=agent.batch_steps)
    assert agent.updates == 1
    after = agent.state_dict()
    return max(np.abs(after[k] - before[k]).max() for k in before if k.startswith("enc."))


# ---- pixels --------------------------------------------------------------- #
def test_frame_shows_position_and_angle_but_not_velocity():
    base = soln.render_frame([0.0, 0.0, 0.0, 0.0])
    assert base.shape == (soln.FRAME_H, soln.FRAME_W) and base.dtype == np.uint8
    assert np.array_equal(base, soln.render_frame([0.0, 2.0, 0.0, -3.0]))
    assert not np.array_equal(base, soln.render_frame([0.01, 0.0, 0.0, 0.0]))
    assert not np.array_equal(base, soln.render_frame([0.0, 0.0, 0.01, 0.0]))


def test_mirrored_state_gives_mirrored_frame():
    assert np.array_equal(soln.render_frame([0.7, 0, 0.1, 0])[:, ::-1], soln.render_frame([-0.7, 0, -0.1, 0]))


@pytest.mark.slow
@pytest.mark.parametrize("x, theta", [(0.0, 0.0), (0.5, 0.1), (-1.3, -0.2), (2.2, 0.2)])
def test_frame_matches_gymnasium(x, theta):
    """Gymnasium's 400 x 600 frame in grayscale, cropped and block-averaged, is the same picture."""
    pytest.importorskip("pygame")
    cartpole = pytest.importorskip("gymnasium.envs.classic_control.cartpole")
    env = cartpole.CartPoleEnv(render_mode="rgb_array")
    env.reset(seed=0)
    env.state = np.array([x, 0.0, theta, 0.0])
    gray = env.render() @ np.array([0.299, 0.587, 0.114])
    env.close()
    crop = 255.0 - gray[148:340].reshape(soln.FRAME_H, 6, soln.FRAME_W, 6).mean(axis=(1, 3))
    # the track line and the axle dot are the only things render_frame() leaves out
    assert np.corrcoef(crop.ravel(), soln.render_frame([x, 0.0, theta, 0.0]).ravel())[0, 1] > 0.95


# ---- frame history -------------------------------------------------------- #
def test_history_stacks_frames_and_resets_between_episodes():
    agent = small_agent()
    a, b = [0.0, 0, 0.0, 0], [0.1, 0, 0.05, 0]
    fa, fb = soln.render_frame(a), soln.render_frame(b)
    assert np.array_equal(agent._observe(a), np.stack([fa, fa, fa]))
    assert np.array_equal(agent._observe(b), np.stack([fa, fa, fb]))
    assert np.array_equal(agent._observe(b), np.stack([fa, fa, fb]))  # the same observation is not a new frame
    agent.freeze()
    agent.end_episode()  # must clear the history even when frozen
    assert np.array_equal(agent._observe(b), np.stack([fb, fb, fb]))


def test_rollout_pairs_overlap_and_preserve_a_stationary_frame():
    agent = small_agent()
    a, b = [0.0, 0, 0.0, 0], [0.1, 0, 0.05, 0]
    fa, fb = soln.render_frame(a), soln.render_frame(b)
    agent.learn(a, agent.act(a), 1.0, b, False)
    agent.learn(b, agent.act(b), 1.0, b, True)
    agent.end_episode()
    assert np.array_equal(agent._obs[0], np.stack([fa, fa, fa]))
    assert np.array_equal(agent._next_obs[0], np.stack([fa, fa, fb]))
    assert np.array_equal(agent._obs[1], agent._next_obs[0])
    assert np.array_equal(agent._next_obs[1], np.stack([fa, fb, fb]))


# ---- losses --------------------------------------------------------------- #
def test_sigreg_prefers_a_standard_normal_to_collapsed_or_misscaled_embeddings():
    gen = torch.Generator().manual_seed(0)
    z, directions = torch.randn(256, 16, generator=gen), torch.randn(16, 64, generator=gen)
    good = soln.sigreg(z, directions)
    assert soln.sigreg(torch.zeros(256, 16), directions) > 10 * good
    assert soln.sigreg(z * 0.1, directions) > 10 * good
    assert soln.sigreg(z + 2.0, directions) > 10 * good


def test_prediction_loss_reaches_encoder_through_both_embeddings():
    agent = small_agent()
    z = agent.randn(8, agent.emb_dim).requires_grad_()
    z_next = agent.randn(8, agent.emb_dim).requires_grad_()
    act = torch.zeros(8, dtype=torch.long, device=soln.DEVICE)
    agent.jepa_loss(z, act, z_next)[0].backward()
    assert z.grad.abs().sum() > 0 and z_next.grad.abs().sum() > 0


def test_prediction_uses_the_action_leaving_the_current_stack():
    agent = small_agent()
    # Make the predictor copy the "push right" bit into every output.
    with torch.no_grad():
        for p in agent.predictor.parameters():
            p.zero_()
        agent.predictor[0].weight[0, -1] = 1.0
        agent.predictor[-1].weight[:, 0] = 1.0
    z = torch.zeros(2, agent.emb_dim, device=soln.DEVICE)
    act = torch.tensor([0, 1], device=soln.DEVICE)
    target = act.float()[:, None].expand_as(z)
    assert agent.jepa_loss(z, act, target)[0].item() == 0
    assert agent.jepa_loss(z, act.flip(0), target)[0].item() == 1


def test_encoder_is_trained_by_either_loss_and_by_nothing_else():
    assert encoder_change(small_agent(rl_grad=False)) > 0                 # JEPA only
    assert encoder_change(small_agent(jepa_coef=0.0)) > 0                 # PPO only
    assert encoder_change(small_agent(jepa_coef=0.0, rl_grad=False)) == 0  # neither


def test_clipped_surrogate_respects_advantage_sign():
    agent = small_agent(clip=0.2, vf_coef=0.0)
    with torch.no_grad():
        for p in agent.pi.parameters():
            p.zero_()  # each action now has probability 0.5
    z = torch.zeros(4, agent.emb_dim, device=soln.DEVICE)
    logp_old = z.new_tensor([0.25, 0.25, 0.8, 0.8]).log()
    adv = z.new_tensor([1, -1, 1, -1])
    loss, _, clipfrac = agent.ppo_loss(z, z.new_zeros(4, dtype=torch.long), logp_old, adv, adv)
    assert loss.item() == pytest.approx(-(1.2 - 2.0 + 0.625 - 0.8) / 4)
    assert clipfrac == 1.0


def test_gae_bootstraps_at_truncation_and_batch_end_but_stops_at_failure():
    agent = small_agent(gamma=0.5, lam=0.5)
    with torch.no_grad():
        for p in agent.vf.parameters():
            p.zero_()
        agent.vf[-1].bias.fill_(1.0)  # scaled value 1 means V = 2
    obs = np.zeros(4)
    agent.learn(obs, 0, 1.0, obs, False)
    agent.learn(obs, 0, 1.0, obs, True)
    agent.end_episode()
    agent.learn(obs, 0, 3.0, obs, False)
    agent.end_episode()
    agent.learn(obs, 0, 5.0, obs, False)
    adv, ret = agent._advantages(torch.as_tensor(np.stack(agent._next_obs), device=soln.DEVICE))
    np.testing.assert_allclose(adv, [-0.25, -1, 2, 4])
    np.testing.assert_allclose(ret, adv + 2)


def test_joint_update_is_seeded_and_trains_all_four_networks():
    # The default interface rollout can be shorter than a full batch. Exercise two actual updates here.
    a, b = small_agent(minibatch=5), small_agent(minibatch=5)
    before = a.snapshot()
    for agent in (a, b):
        rollout(agent, n_steps=2 * agent.batch_steps)
        assert agent.updates == 2 and not agent._obs
        assert all(np.isfinite(v) for v in agent.stats().values())  # final minibatch has one sample
    after = a.state_dict()
    for name in ("enc", "predictor", "pi", "vf"):
        assert any(not np.array_equal(before[k], after[k]) for k in after if k.startswith(name + "."))
    for k, v in b.state_dict().items():
        assert np.array_equal(after[k], v)
