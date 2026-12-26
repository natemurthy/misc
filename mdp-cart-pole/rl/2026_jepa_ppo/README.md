# 2026: JEPA + PPO for CartPole from pixels

**Previous:** [2018 SAC](../2018_sac/README.md) · **Policy reference:** [2017 PPO](../2017_ppo/README.md)

In the 2017 PPO paper, the agent learns to push left or right by directly observing physical state variables and
maximizing its reward. With JEPA, the agent instead learns through observation from images of the carte pole as the
pixels on the screen change, and so JEPA introduces an image encoder with the task: given the current image history and
the chosen action, predict the embedding of the image rollout. Both tasks train the same encoder. At inference, the
encoder and actor (using PPO) alone choose the action.

This example combines the 2025 [JEPA for RL][jepa] CartPole experiment with the 2026 [LeWM training loss][lewm]
from `stable-worldmodel`. It uses the local environment and PPO training loop. All data comes from the current
policy's interactions with the environment.

## Run

From `rl/`, with NumPy, PyTorch, matplotlib and tqdm installed:

```sh
python main.py --soln 2026_jepa_ppo --mode train --episodes 449 --seed 0 --no-render
python main.py --soln 2026_jepa_ppo --mode infer --episodes 20 --seed 99 --theta0 0 --no-render
python main.py --soln 2026_jepa_ppo --mode infer --theta0 -11
```

`--no-render` turns off the live plot. The agent still gets images. The terminal progress bar shows completed
episodes, `reward` (steps survived, up to 500), `avg100` and the best 100-episode average so far. The remaining
numbers summarize the last training update:

| Field | Meaning |
|---|---|
| `kl`, `clipfrac` | Estimated policy change and fraction of probability ratios outside the clipping interval |
| `pred` | Mean squared next-embedding prediction error before weighting |
| `sigreg` | Gaussian regularization penalty before weighting |
| `emb_std` | Standard deviation across the minibatch, averaged over embedding coordinates |

The first update takes 512 steps. A falling prediction error together with `emb_std` near zero can indicate
collapse: the encoder gives every image the same embedding. The driver saves the best checkpoint to
`cartpole_2026_jepa_ppo.npz`, including the hyperparameters. For runs shorter than 100 episodes it saves the
current weights. A run shorter than one rollout saves the initial weights.

### Compare training objectives

Use a separate model path for each experiment. Both commands keep the same observations and PPO heads.
The episode counts here and above match the completed episodes for seed 0 in the [results](#results).

```sh
# Train the encoder with PPO alone.
python main.py --soln 2026_jepa_ppo --no-render --episodes 502 --hparam jepa_coef=0 --model pixel_ppo.npz

# Train the encoder with JEPA alone. PPO still trains the actor and critic.
python main.py --soln 2026_jepa_ppo --no-render --episodes 3211 --hparam rl_grad=False --model jepa_only_encoder.npz
```

For a fair comparison, match the number of environment steps. Two runs with the same episode count can see
very different amounts of data as the policies improve. The [2017 agent](../2017_ppo/soln.py) has access to the
exact state, including both velocities. `jepa_coef=0` is the control for measuring the effect of JEPA on images.

## From observations to actions

1. **Render.** The shared [CartPole environment](../common/env.py) supplies four numbers. `render_frame()` draws
   a 32 × 100 grayscale image using only cart position and pole angle. This NumPy renderer approximates the
   [Gymnasium](../gym/README.md) view cropped to rows 148–339 and reduced by a factor of six, omitting the track
   line and axle dot. Antialiasing makes subpixel motion visible. The agent never reads either velocity.
2. **Stack.** A new episode starts with three copies of its first frame. After action $a_t$, the stack
   $(f_{t-2},f_{t-1},f_t)$ shifts to $(f_{t-1},f_t,f_{t+1})$. The rollout stores these pairs before shuffling.
   Call `end_episode()` even in frozen evaluation so the next episode starts with a fresh history.
3. **Encode.** Average each group of four rows. Keep the latest image and both successive frame differences,
   amplifying the differences by five. A convolution slides 32 learned filters across the track. Each filter
   contributes two numbers: the sum of its activations and the sum weighted by horizontal pixel coordinate.
   The first lets the same motion detector work anywhere; the second preserves where it fired. A linear layer
   produces the 64-dimensional embedding $z_t$.
4. **Act.** A tanh network maps $z_t$ to two logits. Training samples from the softmax; frozen inference picks
   the larger logit. A separate tanh network estimates the value. Each has one hidden layer of 64 units.

## Training loss

The predictor is a two-layer MLP with a ReLU. Its input is the concatenation of $z_t$ and the two-element
one-hot encoding of $a_t$. Its target is $z_{t+1}$, computed by the same encoder on the actual successor stack.
The predictor has no access to that successor when making its prediction.

```text
L_pred = MSE(predictor(z_t, one_hot(a_t)), z_{t+1})
L_sig  = (SIGReg(z_t) + SIGReg(z_{t+1})) / 2
L_ppo  = negative clipped surrogate + vf_coef * value MSE - ent_coef * policy entropy
L      = L_ppo + jepa_coef * (L_pred + sigreg_coef * L_sig)
```

The CartPole paper uses a vision transformer and a moving-average target encoder. Here a small convolutional
encoder keeps CPU training practical. Following LeWM, the prediction loss updates **both** sides of the pair.
[SIGReg][sigreg] discourages collapse by comparing random one-dimensional projections of each minibatch with a
standard normal distribution. We use 16 random directions per minibatch, shared between the two time steps.
The [implementation][sigreg-code] is adapted under the [MIT license](LICENSE.stable-worldmodel).

The [PPO update](../2017_ppo/README.md#the-method) uses the old action log probabilities and values recorded
during collection. Generalized advantage estimation stops at each episode boundary. The critic bootstraps at
time limits and rollout boundaries; a true failure has zero successor value. To keep the value loss on a
similar scale to the other losses, the value head predicts $(1-\gamma)V$. The agent undoes that scaling for
advantage estimation and applies it to the target for value regression.

Each 512-step rollout gets four shuffled passes with minibatches of 64. Every minibatch recomputes embeddings,
backpropagates the combined loss once, clips the global gradient norm to 0.5 and takes one Adam step at 0.001.
Defaults: $\gamma=0.99$, $\lambda=0.95$, PPO clip 0.2, `vf_coef=0.5`, `ent_coef=0`, `jepa_coef=0.1`,
`sigreg_coef=0.02`, `rl_grad=True`. Setting `sigreg_coef=0` disables just the regularizer.

## Results

For each run, we kept the checkpoint with the highest 100-episode moving average (`best100`) within 100,000
environment steps. Only completed episodes counted. Training starts were uniform over ±12°. Each angle column
gives the mean steps survived over 20 greedy episodes, with the evaluation environment seeded at 99 for each
column. The cap is 500.

| Encoder training | Seed | Episodes | Best episode | best100 | 0° | −8° | +8° | −11° | +11° |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| JEPA + PPO | 0 | 449 | 444 | 447.1 | 500 | 500 | 500 | 500 | 500 |
| JEPA + PPO | 1 | 458 | 443 | 406.3 | 500 | 500 | 500 | 500 | 500 |
| PPO only | 0 | 502 | 413 | 381.0 | 500 | 500 | 500 | 500 | 500 |
| PPO only | 1 | 420 | 253 | 388.4 | 500 | 330.1 | 500 | 14.65 | 500 |
| JEPA only | 0 | 3,211 | 2,918 | 120.2 | 289.85 | 205.65 | 13.6 | 151.95 | 10 |

Both joint checkpoints reached the cap on all 100 evaluation episodes per seed. PPO alone also reached it
on every evaluation episode for seed 0, but struggled with leftward tilts for seed 1. The training averages
include exploration, which explains how a greedy policy can score 500 even when `best100` is lower.

These are two seeds on one simulated task. The image encoder uses a fixed camera and filters specialized to a
horizontal track. Earlier trials with a generic two-layer CNN and different optimizer settings favored PPO alone.
The result is sensitive to those choices. There was no test on real camera footage.

## Comparison with 2017 PPO

[`2017_ppo`](../2017_ppo/README.md) is the better solution for balancing CartPole when the physical state is
available. `2026_jepa_ppo` solves a harder problem: learning to balance from vision alone. Both achieve full
500-step performance in evaluation.

### Architecture

| | [2017 PPO](../2017_ppo/README.md) | 2026 JEPA + PPO |
|---|---|---|
| Observation | 4 physical state variables | 3 consecutive 32 × 100 grayscale images |
| Input dimensions | 4 | 9,600 |
| State representation | Explicit | Learned 64-dimensional embedding |
| Encoder | None | CNN |
| Actor | PPO | PPO |
| Critic | Value network | Value network |
| World model | None | Action-conditioned latent predictor |
| Training signal | Reward | Reward + predictive representation learning |
| Learned parameters | 9,155 | 24,963 |
| Implementation SLOC | 119 | 193 |

2017 PPO:

```text
(x, ẋ, θ, θ̇)
      │
      ├── Actor  ──▶ Left / Right
      └── Critic ──▶ Expected return
```

2026 JEPA + PPO:

```text
Three consecutive images
          │
     CNN Encoder
          │
     Embedding zₜ
          │
          ├── Actor  ──────▶ Left / Right
          ├── Critic ─────▶ Expected return
          │
          └── Predictor ◀── Action
                  │
                  ▼
             Predicted zₜ₊₁
                  │
              JEPA loss ◀── Actual zₜ₊₁
```

The predictor is only needed during training.

### Empirical performance

With a 100,000-environment-step training budget on seed 0:

| Metric | 2017 PPO | 2026 JEPA + PPO |
|---|---:|---:|
| Best 100-episode training average | **500** | 447.1 |
| Learned parameters | **9,155** | 24,963 |
| Training + evaluation wall time¹ | **23 s** | 165 s |
| Frozen evaluation: 0° | 500 | 500 |
| Frozen evaluation: −8° | 500 | 500 |
| Frozen evaluation: +8° | 500 | 500 |
| Frozen evaluation: −11° | 500 | 500 |
| Frozen evaluation: +11° | 500 | 500 |

¹ Indicative timings from separate batches of concurrent CPU runs.

JEPA + PPO takes roughly 7× longer and uses 2.7× as many parameters while matching final evaluation performance.

### Sample efficiency

Mean reward over the most recent 20 completed training episodes at each environment-step milestone on seed 0:

| Environment steps | 2017 PPO | 2026 JEPA + PPO |
|---:|---:|---:|
| 10,000 | 91 | **215** |
| 20,000 | 203 | **453** |
| 30,000 | **210** | 101 |
| 40,000 | **405** | 220 |
| 50,000 | **500** | 368 |
| 60,000 | **500** | 447 |
| 70,000 | **500** | 478 |
| 80,000 | **500** | 400 |
| 90,000 | **500** | 417 |
| 100,000 | 500 | 500 |

JEPA + PPO initially learned faster on this run, then dropped sharply around 30,000 steps. State-based PPO was
much more stable afterward. Because the two agents also use different optimization settings (`batch_steps`,
`epochs`, `lr`), this trajectory difference cannot be attributed to JEPA alone.

### Does JEPA help on pixels?

Holding the pixel observations, encoder architecture and PPO settings constant isolates the effect of the JEPA
loss:

| Training objective | Best avg100 (seed 0) | Best avg100 (seed 1) |
|---|---:|---:|
| Pixel PPO (`jepa_coef=0`) | 381.0 | 388.4 |
| **Pixel JEPA + PPO** | **447.1** | **406.3** |
| Improvement | +17.3% | +4.6% |

The predictive loss improved `best100` on both seeds with the final encoder, though two seeds do not establish a
general advantage and earlier trials with a generic two-layer CNN produced the opposite result.

### When to choose each

| Application | Choice |
|---|---|
| Simulated CartPole with known state | 2017 PPO |
| Physical CartPole with position and velocity sensors | 2017 PPO |
| Physical CartPole observed through a camera | 2026 JEPA + PPO (as a research starting point) |
| Studying representation learning | 2026 JEPA + PPO |
| Lowest computational cost between these two | 2017 PPO |

The step from `2017_ppo` to `2026_jepa_ppo` is that the agent learns a control-ready representation of the
physical system directly from images without being handed position, angle or velocities—extending the lineage
from learning how to control a dynamical system to jointly learning how to perceive and control one.

## Tests

```sh
python -m pytest -q tests/test_2026_jepa_ppo.py
python -m pytest -q -k 2026_jepa_ppo
```

The first command covers the agent interface, frame pairing, action conditioning, collapse penalty, PPO clipping,
advantage estimation and gradient flow. With `gymnasium[classic-control]` installed it also checks the images
against Gymnasium's renderer. The second command adds the CLI round trip and a learning test from scratch.

## References

- J. Schulman et al., [Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347), 2017.
- T. Kenneweg, P. Kenneweg and B. Hammer, [JEPA for RL][jepa], 2025.
- R. Balestriero and Y. LeCun, [LeJEPA][sigreg], 2025.
- GalilAI, `stable-worldmodel`: [LeWM training objective][lewm] and [SIGReg][sigreg-code], 2026.

[jepa]: https://arxiv.org/abs/2504.16591
[sigreg]: https://arxiv.org/abs/2511.08544
[lewm]: https://github.com/galilai-group/stable-worldmodel/blob/21446f1ede6d5284e981bd7b47f432b994e6d812/scripts/train/lewm.py#L58-L88
[sigreg-code]: https://github.com/galilai-group/stable-worldmodel/blob/21446f1ede6d5284e981bd7b47f432b994e6d812/stable_worldmodel/wm/loss.py#L6-L39
