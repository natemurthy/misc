# Lean

Getting started with writing mathematical proofs in the Lean programming language


## Install

```
curl https://elan.lean-lang.org/elan-init.sh -sSf | sh
```

Results in about 3.1 GB in dependencies, add `~/.elan/bin` to `$PATH`


## Test, Eval, and Verify

Some simple theorems of summing natural numbers together:

```
lake env lean NatProofs/Basic.lean
lake build
```

The `.lake/` subdir will be about 7.3 GB
