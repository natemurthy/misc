"""
2026: JEPA + PPO, learning to balance CartPole from three consecutive images.

References
    T. Kenneweg, P. Kenneweg, B. Hammer, "JEPA for RL: Investigating
    Joint-Embedding Predictive Architectures for Reinforcement Learning",
    ESANN 2025. https://arxiv.org/abs/2504.16591
    LeWM, the JEPA world model in galilai-group/stable-worldmodel (2026).
    https://github.com/galilai-group/stable-worldmodel
    R. Balestriero, Y. LeCun, "LeJEPA", 2025 (the SIGReg regularizer).
    https://arxiv.org/abs/2511.08544

What changed from PPO (2017)
    The 2017 agent is handed the state (x, x_dot, theta, theta_dot). This one
    sees only images, the last three 32 x 100 grayscale frames, and has to work
    out positions and velocities for itself. PPO still chooses the actions, but
    its actor and critic read a learned embedding z. A second training objective
    asks a predictor to estimate z_{t+1} from z_t and the action.

Losses (every minibatch, one Adam step on all networks together)
    z = enc(f_{t-2}, f_{t-1}, f_t),   z' = enc(f_{t-1}, f_t, f_{t+1})
    L_ppo  = clipped surrogate + vf_coef * value loss - ent_coef * entropy, on z
    L_pred = mse(predictor(z, a), z')          (gradient flows through z' too, as in LeWM)
    L_sig  = SIGReg(z, z')                     (keeps the embeddings from collapsing)
    loss   = L_ppo + jepa_coef * (L_pred + sigreg_coef * L_sig)

    jepa_coef=0 is the baseline, PPO from pixels. rl_grad=False stops the PPO
    gradient at z, so the encoder learns from the JEPA loss alone.

The environment supplies the four-number state. Only the image of the cart at
x and the pole at theta reaches the networks. Neither velocity is read.
"""

import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.deep import DEVICE, TorchAgent, mlp  # noqa: E402

# --------------------------------------------------------------------------- #
# Pixels: Gymnasium's CartPole-v1 scene, cropped and shrunk 6x                #
# --------------------------------------------------------------------------- #
FRAME_H, FRAME_W, N_FRAMES = 32, 100, 3
_SHRINK = 6.0        # Gymnasium screen pixels per pixel here
_SCALE = 600 / 4.8   # Gymnasium screen pixels per meter
_BOTTOM = 60.0       # screen height at which the crop starts; the track is at 100
_PX = (np.arange(FRAME_W) + 0.5) * _SHRINK
_PY = (_BOTTOM + (np.arange(FRAME_H)[::-1] + 0.5) * _SHRINK)[:, None]
_CART, _POLE = 1.0, 1.0 - 161 / 255  # darkness (1 - luminance) of Gymnasium's colours


def _coverage(dist, half):
    """Fraction of a pixel at distance `dist` from the centre line of a bar of half-width `half` that is covered."""
    return np.clip((half - np.abs(dist)) / _SHRINK + 0.5, 0.0, 1.0)


def render_frame(obs):
    """
    uint8 image (FRAME_H, FRAME_W) of the cart and pole, background 0. Edges are
    antialiased: the pole tip moves a fraction of a pixel per step, and those grey
    levels are the only trace of the velocities.
    """
    cart_x, theta = float(obs[0]) * _SCALE + 300.0, float(obs[2])
    dx = _PX - cart_x
    cart = _coverage(dx, 25.0) * _coverage(_PY - 100.0, 15.0)
    dy = _PY - 107.5  # the axle
    s, c = np.sin(theta), np.cos(theta)
    pole = _coverage(dx * c - dy * s, 5.0) * _coverage(dx * s + dy * c - 57.5, 62.5)
    image = cart * _CART * (1.0 - pole) + pole * _POLE  # the pole is drawn over the cart
    return np.round(image * 255.0).astype(np.uint8)


# --------------------------------------------------------------------------- #
# JEPA pieces                                                                 #
# --------------------------------------------------------------------------- #
class Encoder(nn.Module):
    """Detect the same motion anywhere along the track while retaining its horizontal position."""

    def __init__(self, emb_dim):
        super().__init__()
        self.conv = nn.Conv1d(N_FRAMES * (FRAME_H // 4), 32, 5, padding=2, bias=False)
        self.out = nn.Linear(2 * self.conv.out_channels, emb_dim)
        self.register_buffer("x", torch.linspace(-1, 1, FRAME_W), persistent=False)

    def forward(self, frames):
        # Average groups of four rows, preserving every column. Amplify small frame differences.
        rows = frames.float().reshape(-1, N_FRAMES, FRAME_H // 4, 4, FRAME_W).mean(dim=3)
        a, b, c = (rows / 255.0).unbind(dim=1)
        signal = torch.cat([c, 5 * (c - b), 5 * (b - a)], dim=1)
        features = self.conv(signal).relu()
        # Sum each feature map and its first spatial moment. x is a fixed grid of pixel coordinates.
        return self.out(torch.cat([features.sum(-1), (features * self.x).sum(-1)], dim=1))


def sigreg(z, directions, knots=17):
    """
    Sketched isotropic Gaussian regularizer: project the batch z (B, D) onto random
    directions (D, P) and measure how far each 1-D projection is from a standard
    normal with the Epps-Pulley statistic, which compares characteristic functions.
    A collapsed batch (all embeddings equal) scores badly in every direction.

    Adapted from stable_worldmodel/wm/loss.py. See LICENSE.stable-worldmodel.
    """
    t = torch.linspace(0.0, 3.0, knots, device=z.device)
    phi = torch.exp(-t.square() / 2.0)
    weights = torch.full((knots,), 2.0 * 3.0 / (knots - 1), device=z.device)
    weights[[0, -1]] /= 2.0
    x_t = (z @ F.normalize(directions, dim=0)).unsqueeze(-1) * t
    err = (x_t.cos().mean(0) - phi).square() + x_t.sin().mean(0).square()
    return (err @ (weights * phi)).mean() * len(z)


class JEPAPPOAgent(TorchAgent):
    name = "2026_jepa_ppo"
    supports_wide_angles = True

    def __init__(self, emb_dim=64, hidden=64, lr=1e-3, gamma=0.99, lam=0.95, batch_steps=512, minibatch=64, epochs=4,
                 clip=0.2, ent_coef=0.0, vf_coef=0.5, max_grad_norm=0.5, jepa_coef=0.1, sigreg_coef=0.02,
                 sigreg_proj=16, rl_grad=True, seed=None):
        super().__init__(seed)
        if not 0 <= gamma < 1:
            raise ValueError("gamma must be in [0, 1) for the scaled critic")
        if min(batch_steps, minibatch, epochs, sigreg_proj) < 1:
            raise ValueError("batch_steps, minibatch, epochs and sigreg_proj must be positive")
        if jepa_coef < 0 or sigreg_coef < 0:
            raise ValueError("JEPA and SIGReg weights must be nonnegative")
        self.emb_dim, self.hidden, self.lr, self.gamma, self.lam = emb_dim, hidden, lr, gamma, lam
        self.batch_steps, self.minibatch, self.epochs = batch_steps, minibatch, epochs
        self.clip, self.ent_coef, self.vf_coef, self.max_grad_norm = clip, ent_coef, vf_coef, max_grad_norm
        self.jepa_coef, self.sigreg_coef, self.sigreg_proj = jepa_coef, sigreg_coef, sigreg_proj
        self.rl_grad = rl_grad
        self.enc = Encoder(emb_dim)
        self.predictor = mlp([emb_dim + 2, hidden, emb_dim], nn.ReLU)
        self.pi = mlp([emb_dim, hidden, 2], nn.Tanh)
        self.vf = mlp([emb_dim, hidden, 1], nn.Tanh)  # predicts (1 - gamma) * V, see _update()
        self.register(enc=self.enc, predictor=self.predictor, pi=self.pi, vf=self.vf)
        self.params = [p for m in self.modules.values() for p in m.parameters()]
        self.opt = torch.optim.Adam(self.params, lr=lr)
        self._stack = self._pose = self._last = None
        self._stats = {"kl": 0.0, "clipfrac": 0.0, "pred": 0.0, "sigreg": 0.0, "emb_std": 0.0}
        self.updates = 0
        self._reset_rollout()

    def _reset_rollout(self):
        self._obs, self._act, self._logp, self._rew = [], [], [], []
        self._val, self._term, self._next_obs, self._done = [], [], [], []

    # ---- pixels ----------------------------------------------------------- #
    def _observe(self, obs, *, advance=False):
        """Cache a stack for act() and learn(). A transition always advances time, even at a standstill."""
        pose = (float(obs[0]), float(obs[2]))
        if advance or self._pose != pose:
            frame = render_frame(obs)
            if self._stack is None:
                self._stack = np.repeat(frame[None], N_FRAMES, axis=0)
            else:
                # Leave stored transitions intact, including the one just used to choose the action.
                self._stack = np.concatenate([self._stack[1:], frame[None]])
            self._pose = pose
        return self._stack

    def end_episode(self):
        super().end_episode()
        self._stack = self._pose = self._last = None  # reset history even when frozen

    # ---- policy ----------------------------------------------------------- #
    def _policy_and_value(self, stack):
        with torch.no_grad():
            z = self.enc(torch.as_tensor(stack[None], device=DEVICE))
            value = None if self.frozen else float(self.vf(z)) / (1.0 - self.gamma)
            return F.log_softmax(self.pi(z)[0], dim=-1), value

    def act(self, obs):
        logp_all, v = self._policy_and_value(self._observe(obs))
        if self.frozen:
            if logp_all[0] == logp_all[1]:
                return self._tie_break()
            return int(torch.argmax(logp_all))
        probs = torch.exp(logp_all).cpu().numpy().astype(np.float64)
        probs /= probs.sum()
        a = int(self.rng.choice(2, p=probs))
        self._last = (logp_all, v)
        return a

    # ---- rollout collection ---------------------------------------------- #
    def _learn(self, obs, action, reward, next_obs, terminated):
        stack = self._observe(obs)
        logp_all, v = self._last if self._last is not None else self._policy_and_value(stack)
        self._last = None
        self._obs.append(stack)
        self._act.append(int(action))
        self._logp.append(float(logp_all[int(action)]))
        self._rew.append(float(reward))
        self._val.append(v)
        self._term.append(float(terminated))
        self._next_obs.append(self._observe(next_obs, advance=True))
        self._done.append(float(terminated))
        if len(self._obs) >= self.batch_steps:
            self._update()

    def _end_episode(self):
        if self._done:
            self._done[-1] = 1.0  # episode boundary (termination or truncation)

    # ---- losses ----------------------------------------------------------- #
    def jepa_loss(self, z, act, z_next):
        """Return (L_pred, L_sig): next-embedding prediction error and the anti-collapse term."""
        pred = self.predictor(torch.cat([z, F.one_hot(act, 2).float()], dim=1))
        if not self.sigreg_coef:
            return F.mse_loss(pred, z_next), z.new_zeros(())
        directions = self.randn(self.emb_dim, self.sigreg_proj)
        return F.mse_loss(pred, z_next), 0.5 * (sigreg(z, directions) + sigreg(z_next, directions))

    def ppo_loss(self, z, act, logp_old, adv, ret):
        """Return (loss, approximate KL, clip fraction). The same objective as 2017_ppo, on embeddings."""
        logp_all = F.log_softmax(self.pi(z), dim=-1)
        logp = logp_all.gather(1, act.unsqueeze(1)).squeeze(1)
        ratio = torch.exp(logp - logp_old)
        pi_loss = -torch.min(ratio * adv, torch.clamp(ratio, 1.0 - self.clip, 1.0 + self.clip) * adv).mean()
        v_loss = F.mse_loss(self.vf(z).squeeze(1), ret)
        entropy = -(torch.exp(logp_all) * logp_all).sum(dim=1).mean()
        loss = pi_loss + self.vf_coef * v_loss - self.ent_coef * entropy
        kl = (logp_old - logp).detach().mean()
        clipfrac = (torch.abs(ratio - 1.0) > self.clip).float().mean()
        return loss, float(kl), float(clipfrac)

    # ---- update ----------------------------------------------------------- #
    def _advantages(self, next_obs):
        """Generalized advantage estimation over the batch, exactly as in 2017_ppo."""
        rew, val = np.array(self._rew), np.array(self._val)
        term, done = np.array(self._term), np.array(self._done)
        done[-1] = 1.0  # the batch ends here; the last step's successor is bootstrapped through V(s') below
        with torch.no_grad():
            v_next = torch.cat([self.vf(self.enc(b)) for b in next_obs.split(256)]).squeeze(1)
        v_next = v_next.cpu().numpy().astype(np.float64) / (1.0 - self.gamma)
        deltas = rew + self.gamma * (1.0 - term) * v_next - val
        adv = np.zeros_like(deltas)
        running = 0.0
        for t in range(len(deltas) - 1, -1, -1):
            running = deltas[t] + self.gamma * self.lam * (1.0 - done[t]) * running
            adv[t] = running
        return adv, adv + val

    def _update(self):
        obs = torch.as_tensor(np.array(self._obs), device=DEVICE)
        next_obs = torch.as_tensor(np.array(self._next_obs), device=DEVICE)
        act = torch.as_tensor(self._act, dtype=torch.long, device=DEVICE)
        logp_old = torch.as_tensor(self._logp, dtype=torch.float32, device=DEVICE)
        adv, ret = self._advantages(next_obs)
        adv = torch.as_tensor((adv - adv.mean()) / (adv.std() + 1e-8), dtype=torch.float32, device=DEVICE)
        # Returns reach 1 / (1 - gamma) = 100. The critic shares the encoder here, so an unscaled value loss
        # would drown the policy and JEPA gradients; it learns (1 - gamma) * V, which stays within [0, 1].
        ret = torch.as_tensor(ret * (1.0 - self.gamma), dtype=torch.float32, device=DEVICE)

        log = []
        for _ in range(self.epochs):
            perm = self.rng.permutation(len(obs))
            for start in range(0, len(obs), self.minibatch):
                idx = torch.as_tensor(perm[start:start + self.minibatch], dtype=torch.long, device=DEVICE)
                z = self.enc(obs[idx])
                loss, kl, clipfrac = self.ppo_loss(z if self.rl_grad else z.detach(), act[idx], logp_old[idx],
                                                   adv[idx], ret[idx])
                pred_loss = sig_loss = z.new_zeros(())
                if self.jepa_coef > 0:
                    pred_loss, sig_loss = self.jepa_loss(z, act[idx], self.enc(next_obs[idx]))
                    loss = loss + self.jepa_coef * (pred_loss + self.sigreg_coef * sig_loss)
                self.opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(self.params, self.max_grad_norm)
                self.opt.step()
                spread = z.detach().std(dim=0, unbiased=False).mean()
                log.append((kl, clipfrac, float(pred_loss.detach()), float(sig_loss.detach()), float(spread)))
        self._stats = dict(zip(self._stats, np.mean(log, axis=0).tolist()))
        self.updates += 1
        self._reset_rollout()

    # ---- bookkeeping ------------------------------------------------------ #
    def stats(self):
        return dict(self._stats)

    def hparams(self):
        return dict(emb_dim=self.emb_dim, hidden=self.hidden, lr=self.lr, gamma=self.gamma, lam=self.lam,
                    batch_steps=self.batch_steps, minibatch=self.minibatch, epochs=self.epochs, clip=self.clip,
                    ent_coef=self.ent_coef, vf_coef=self.vf_coef, max_grad_norm=self.max_grad_norm,
                    jepa_coef=self.jepa_coef, sigreg_coef=self.sigreg_coef, sigreg_proj=self.sigreg_proj,
                    rl_grad=self.rl_grad)


Agent = JEPAPPOAgent
