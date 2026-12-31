import Std

/-! Exact two-feed arithmetic behind Offset's ETH/BTC reversal study.
The reference is the displayed E₀/B₀, even when its publication times differ.
Prices are integer ticks. Each feed must keep its own scale across the update.
-/

namespace Offset

/-- Divide after casting, so no integer division or rounding occurs. -/
def ratio (a b : Int) : Rat := (a : Rat) / (b : Rat)

/-- A strict sign change from the ETH-only move to the matched move. -/
def Reversal (e₀ e₁ b₀ b₁ : Int) : Prop :=
  (ratio e₀ b₀ < ratio e₁ b₀ ∧ ratio e₁ b₁ < ratio e₀ b₀) ∨
  (ratio e₁ b₀ < ratio e₀ b₀ ∧ ratio e₀ b₀ < ratio e₁ b₁)

variable {a b c d e₀ e₁ b₀ b₁ : Int}

theorem ratio_lt (hb : 0 < b) (hd : 0 < d) :
    ratio a b < ratio c d ↔ a * d < c * b := by
  have pos := Rat.intCast_pos.mpr hd
  unfold ratio
  rw [Rat.div_lt_iff (Rat.intCast_pos.mpr hb), ← Rat.mul_lt_mul_right pos,
      Rat.mul_assoc, Rat.mul_comm (b : Rat) (d : Rat), ← Rat.mul_assoc,
      Rat.div_mul_cancel (Rat.ne_of_gt pos), ← Rat.intCast_mul, ← Rat.intCast_mul,
      Rat.intCast_lt_intCast]

/-- The sign test in research/reversal.py, with the same signed integer products. -/
theorem reversal_iff_product (hb₀ : 0 < b₀) (hb₁ : 0 < b₁) :
    Reversal e₀ e₁ b₀ b₁ ↔ (e₁ - e₀) * (e₁ * b₀ - e₀ * b₁) < 0 := by
  unfold Reversal
  rw [ratio_lt hb₀ hb₀, ratio_lt hb₁ hb₀, ratio_lt hb₀ hb₀, ratio_lt hb₀ hb₁,
      Int.mul_lt_mul_right hb₀, Int.mul_lt_mul_right hb₀]
  rcases Int.lt_trichotomy 0 (e₁ - e₀) with up | flat | down
  · have step := Int.mul_lt_mul_left (b := e₁ * b₀ - e₀ * b₁) (c := 0) up
    rw [Int.mul_zero] at step
    omega
  · rw [← flat, Int.zero_mul]
    omega
  · have step := Int.mul_lt_mul_left_of_neg (b := e₁ * b₀ - e₀ * b₁) (c := 0) down
    rw [Int.mul_zero] at step
    omega

theorem matched_tie_iff (hb₀ : 0 < b₀) (hb₁ : 0 < b₁) :
    ratio e₁ b₁ = ratio e₀ b₀ ↔ e₁ * b₀ - e₀ * b₁ = 0 := by
  have h := ratio_lt (a := e₀) (c := e₁) hb₀ hb₁
  have k := ratio_lt (a := e₁) (c := e₀) hb₁ hb₀
  grind

/-- A simple return, measured from a nonzero reference price. -/
def move (old new : Int) : Rat := ratio new old - 1

private theorem movement (he₀ : 0 < e₀) (hb₀ : 0 < b₀) (hb₁ : 0 < b₁) :
    (ratio e₀ b₀ < ratio e₁ b₀ ↔ 0 < move e₀ e₁) ∧
    (ratio e₁ b₀ < ratio e₀ b₀ ↔ move e₀ e₁ < 0) ∧
    (ratio e₀ b₀ < ratio e₁ b₁ ↔ move b₀ b₁ < move e₀ e₁) ∧
    (ratio e₁ b₁ < ratio e₀ b₀ ↔ move e₀ e₁ < move b₀ b₁) := by
  have up : 1 < ratio e₁ e₀ ↔ e₀ < e₁ := by
    unfold ratio
    rw [Rat.lt_div_iff (Rat.intCast_pos.mpr he₀), Rat.one_mul, Rat.intCast_lt_intCast]
  have down : ratio e₁ e₀ < 1 ↔ e₁ < e₀ := by
    unfold ratio
    rw [Rat.div_lt_iff (Rat.intCast_pos.mpr he₀), Rat.one_mul, Rat.intCast_lt_intCast]
  have h := ratio_lt (a := b₁) (c := e₁) hb₀ he₀
  have k := ratio_lt (a := e₁) (c := b₁) he₀ hb₀
  unfold move
  rw [ratio_lt hb₀ hb₀, ratio_lt hb₀ hb₀, ratio_lt hb₀ hb₁, ratio_lt hb₁ hb₀,
      Int.mul_lt_mul_right hb₀, Int.mul_lt_mul_right hb₀, Int.mul_comm e₀ b₁]
  grind

/-- BTC must move in ETH's direction and strictly further in percentage terms. -/
theorem reversal_iff_moves (he₀ : 0 < e₀) (hb₀ : 0 < b₀) (hb₁ : 0 < b₁) :
    Reversal e₀ e₁ b₀ b₁ ↔
      (0 < move e₀ e₁ ∧ move e₀ e₁ < move b₀ b₁) ∨
      (move e₀ e₁ < 0 ∧ move b₀ b₁ < move e₀ e₁) := by
  obtain ⟨up, down, rise, fall⟩ := movement (e₁ := e₁) he₀ hb₀ hb₁
  unfold Reversal
  rw [up, down, rise, fall]

/-- The BTC bound is a hypothesis. Equality at the ETH threshold gives no call. -/
theorem direction_of_bound (he₀ : 0 < e₀) (hb₀ : 0 < b₀) (hb₁ : 0 < b₁)
    {r : Rat} (hr : 0 ≤ r) (within : -r ≤ move b₀ b₁ ∧ move b₀ b₁ ≤ r)
    (call : r < move e₀ e₁ ∨ move e₀ e₁ < -r) :
    (ratio e₀ b₀ < ratio e₁ b₀ ∧ ratio e₀ b₀ < ratio e₁ b₁) ∨
    (ratio e₁ b₀ < ratio e₀ b₀ ∧ ratio e₁ b₁ < ratio e₀ b₀) := by
  obtain ⟨up, down, rise, fall⟩ := movement (e₁ := e₁) he₀ hb₀ hb₁
  rw [up, down, rise, fall]
  grind

/-- The same guard implies a strictly positive product, excluding both a tie
and a reversal in the integer classifier. -/
theorem product_pos_of_bound (he₀ : 0 < e₀) (hb₀ : 0 < b₀) (hb₁ : 0 < b₁)
    {r : Rat} (hr : 0 ≤ r) (within : -r ≤ move b₀ b₁ ∧ move b₀ b₁ ≤ r)
    (call : r < move e₀ e₁ ∨ move e₀ e₁ < -r) :
    0 < (e₁ - e₀) * (e₁ * b₀ - e₀ * b₁) := by
  have h := direction_of_bound he₀ hb₀ hb₁ hr within call
  rw [ratio_lt hb₀ hb₀, ratio_lt hb₀ hb₁, ratio_lt hb₀ hb₀, ratio_lt hb₁ hb₀,
      Int.mul_lt_mul_right hb₀, Int.mul_lt_mul_right hb₀] at h
  rcases h with ⟨up, rise⟩ | ⟨down, fall⟩
  · exact Int.mul_pos (Int.sub_pos.mpr up) (Int.sub_pos.mpr rise)
  · have step := Int.mul_lt_mul_left_of_neg (b := 0) (c := e₁ * b₀ - e₀ * b₁)
      (Int.sub_neg_of_lt down)
    rw [Int.mul_zero] at step
    exact step.mpr (Int.sub_neg_of_lt fall)

/-- Every admissible BTC simple return preserves the strict ETH direction.
The lower bound on b excludes zero or negative BTC prices. -/
def Safe (e r : Rat) : Prop :=
  ∀ b : Rat, -1 < b → -r ≤ b ∧ b ≤ r → (0 < e ∧ b < e) ∨ (e < 0 ∧ e < b)

theorem safe_iff {e r : Rat} (he : -1 < e) (hr : 0 ≤ r) :
    Safe e r ↔ r < e ∨ e < -r := by
  constructor
  · intro safe
    -- If the range includes ETH's return, choosing b = e makes the ratio flat.
    have outside : ¬(-r ≤ e ∧ e ≤ r) := by
      intro inside
      have tie := safe e he inside
      grind
    grind
  · intro call b _ within
    grind

/-- Strict upper endpoint for age under a linear bound on simple returns.
A nonpositive limit leaves no admissible nonnegative age. -/
def ageLimit (e c v : Rat) : Rat := ((if e < 0 then -e else e) - c) / v

theorem safe_iff_age {e c v t : Rat} (he : -1 < e) (hc : 0 ≤ c)
    (hv : 0 < v) (ht : 0 ≤ t) :
    Safe e (c + t * v) ↔ t < ageLimit e c v := by
  have hr := Rat.add_nonneg hc (Rat.mul_nonneg ht (Rat.le_of_lt hv))
  rw [safe_iff he hr, ageLimit, Rat.lt_div_iff hv]
  split <;> grind

/-- Below the endpoint, an actual BTC move inside the assumed envelope
gives strict agreement in the signed integer classifier. -/
theorem product_pos_of_age (he₀ : 0 < e₀) (he₁ : 0 < e₁)
    (hb₀ : 0 < b₀) (hb₁ : 0 < b₁) {c v t : Rat}
    (hc : 0 ≤ c) (hv : 0 < v) (ht : 0 ≤ t)
    (within : -(c + t * v) ≤ move b₀ b₁ ∧ move b₀ b₁ ≤ c + t * v)
    (young : t < ageLimit (move e₀ e₁) c v) :
    0 < (e₁ - e₀) * (e₁ * b₀ - e₀ * b₁) := by
  have he : -1 < move e₀ e₁ := by
    have pos : 0 < ratio e₁ e₀ := by
      unfold ratio
      rw [Rat.lt_div_iff (Rat.intCast_pos.mpr he₀), Rat.zero_mul, Rat.intCast_pos]
      exact he₁
    unfold move
    grind
  have hr := Rat.add_nonneg hc (Rat.mul_nonneg ht (Rat.le_of_lt hv))
  have safe := (safe_iff_age he hc hv ht).mpr young
  exact product_pos_of_bound he₀ hb₀ hb₁ hr within ((safe_iff he hr).mp safe)

/-- The executable classifier. A flat ETH update is excluded by construction. -/
def label (e₀ e₁ b₀ b₁ : Int) (_ : e₁ ≠ e₀) : Nat :=
  let delta := e₁ * b₀ - e₀ * b₁
  if delta = 0 then 2 else if (e₁ - e₀) * delta < 0 then 1 else 0

theorem label_spec (hb₀ : 0 < b₀) (hb₁ : 0 < b₁) (hm : e₁ ≠ e₀) :
    (label e₀ e₁ b₀ b₁ hm = 1 ↔ Reversal e₀ e₁ b₀ b₁) ∧
    (label e₀ e₁ b₀ b₁ hm = 2 ↔ ratio e₁ b₁ = ratio e₀ b₀) ∧
    (label e₀ e₁ b₀ b₁ hm = 0 ↔ 0 < (e₁ - e₀) * (e₁ * b₀ - e₀ * b₁)) := by
  rw [reversal_iff_product hb₀ hb₁, matched_tie_iff hb₀ hb₁]
  by_cases tie : e₁ * b₀ - e₀ * b₁ = 0
  · simp [label, tie]
  · have product := Int.mul_ne_zero (show e₁ - e₀ ≠ 0 by omega) tie
    by_cases flip : (e₁ - e₀) * (e₁ * b₀ - e₀ * b₁) < 0
    · simp [label, tie, flip, show ¬0 < (e₁ - e₀) * (e₁ * b₀ - e₀ * b₁) by omega]
    · simp [label, tie, flip, show 0 < (e₁ - e₀) * (e₁ * b₀ - e₀ * b₁) by omega]

-- Pyth BTC/USD and ETH/USD on Base, publication second 2025-10-10 21:12:31 UTC.
example : Reversal 383204283347 382614323686 11379918467201 11362200000000 := by
  apply (reversal_iff_product (by decide) (by decide)).mpr
  decide

-- Equality at the call threshold can produce a flat matched ratio.
example : ratio 1001 1001 = ratio 1000 1000 := by
  apply (matched_tie_iff (by decide) (by decide)).mpr
  decide

-- A flat ETH update cannot reverse a strict direction.
example : ¬Reversal 100 100 200 203 := by
  rw [reversal_iff_product (by decide) (by decide)]
  decide

end Offset
