import Mathlib.Tactic

/-!
# Getting Started with Lean 4 + Mathlib: Counting Natural Numbers
-/

-- 1. Lean as a programming language: a recursive function on `ℕ` (natural numbers)
-- Computes 0 + 1 + 2 + ... + n
def sumUpTo : ℕ → ℕ
  | 0 => 0
  | n + 1 => sumUpTo n + (n + 1)

-- Test & inspect with `#check` and `#eval`
#check sumUpTo
#eval sumUpTo 5   -- 15
#eval sumUpTo 10  -- 55

-- 2. Simplest possible proof: definitional equality (`rfl`)
theorem one_plus_one : 1 + 1 = 2 := by
  rfl

-- 3. A property for *all* natural numbers `n : ℕ`
theorem zero_plus_n (n : ℕ) : 0 + n = n := by
  simp

-- 4. A classic counting proof by induction (Gauss's sum formula):
--    2 * (0 + 1 + ... + n) = n * (n + 1)
theorem two_mul_sumUpTo (n : ℕ) : 2 * sumUpTo n = n * (n + 1) := by
  induction n with
  | zero =>
    -- Base case: n = 0
    simp [sumUpTo]
  | succ k ih =>
    -- Inductive step: assume `ih : 2 * sumUpTo k = k * (k + 1)`
    simp [sumUpTo]
    linarith

-- 5. Using our proved theorem to verify a concrete case with `norm_num` or `decide`
example : sumUpTo 100 = 5050 := by
  decide

