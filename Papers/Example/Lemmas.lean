import Papers.Example.Defs

/-! Intermediate lemmas: steps of the paper's proofs that are not numbered results.
An agent adds these freely. They are not claims and are not frozen. -/
namespace Example

theorem cross_term_nonneg (a₁ a₂ b₁ b₂ : ℝ) (ha : a₁ ≤ a₂) (hb : b₁ ≤ b₂) :
    0 ≤ (a₂ - a₁) * (b₂ - b₁) :=
  mul_nonneg (sub_nonneg.2 ha) (sub_nonneg.2 hb)

end Example
