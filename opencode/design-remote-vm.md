# Design: OpenCode on a GCP VM

## Goal

Run OpenCode work on an always-on VM so it can continue when the laptop sleeps or loses its hotspot connection.
Reconnect from the laptop to review progress.

## Proposed architecture

```text
Laptop ── SSH through GCP IAP ──> Compute Engine VM
                                   ├── OpenCode service and sessions
                                   ├── Git working copies
                                   └── Model-provider API access
```

Use a small Linux VM with a persistent disk, no public IP, and outbound internet through Cloud NAT. Access it using
**IAP + SSH**; no OpenCode port needs to be publicly exposed.

## Workflow

1. Push a branch from the laptop; fetch it on the VM. Uncommitted and ignored files are **not** synced by Git.
2. SSH into the VM, open `tmux`, and run OpenCode in the VM's checkout.
3. Start work, then disconnect or close the laptop. The VM and its network remain active.
4. Reconnect and reattach to `tmux`. Review the changes, then explicitly commit and push the branch.

The VM is the source of truth for active sessions and working files. The laptop's existing OpenCode sessions and
uncommitted files do **not** automatically move or sync. Avoid editing the same checkout on both machines concurrently.

## Configuration and security

- Install OpenCode and required development tools on the VM. Copy the tracked `opencode.jsonc` and `AGENTS.md`
  configuration; keep laptop-specific `cli.json` settings separate.
- Connect model providers **on the VM** using securely supplied credentials. Don't commit or copy credential files
  wholesale. Give the VM's service account only the GCP permissions it needs.
- Use OS Login and IAP-restricted SSH. Keep OpenCode bound to localhost.
- Back up the VM disk and OpenCode session data; test restoration. Set GCP budget alerts. VM, disk, NAT/egress, and
  model API usage all incur costs.
- Retain approval prompts: an unattended task can pause waiting for permission or a question. `Ctrl+B` is not required
  to make the VM stay awake.

## Validation before relying on it

Start a harmless multi-step task, disconnect SSH, and reconnect after several minutes. Confirm it completed, the
session is accessible, and files are intact. Also test a VM reboot and backup restore; don't assume an interrupted
in-flight request resumes automatically.

## Optional: local TUI

Instead of SSH + `tmux`, the laptop can connect its OpenCode TUI to the VM's server through an SSH port forward.
This gives a local interface but still uses the VM's sessions and files. Verify reconnect and disconnect behavior
before making it the primary workflow.

**Sources:** [OpenCode remote server](https://opencode.ai/docs/cli/web) ·
[GCP IAP TCP forwarding](https://cloud.google.com/iap/docs/using-tcp-forwarding)
