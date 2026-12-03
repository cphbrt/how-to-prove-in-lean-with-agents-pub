import Papers.Example.Defs
import Papers.Example.Lemmas

/-! The paper's own numbered results, one theorem each, named after the paper's numbering.
These are the CLAIMS: they are listed in `sources/example/claims.txt`, and once frozen
(`tools/check.py example --freeze-all`) the gate reports any change to their statements. -/
namespace Example

/-- **Lemma 1.** For reals `a₁ ≤ a₂` and `b₁ ≤ b₂`, matching in sorted order costs no more than
the crossed matching. -/
theorem lemma_1 (a₁ a₂ b₁ b₂ : ℝ) (ha : a₁ ≤ a₂) (hb : b₁ ≤ b₂) :
    cost a₁ b₁ + cost a₂ b₂ ≤ cost a₁ b₂ + cost a₂ b₁ := by
  have h := cross_term_nonneg a₁ a₂ b₁ b₂ ha hb
  unfold cost
  nlinarith

/-- **Lemma 2.** The cost is symmetric. (Left as a stub to show what an open claim looks like.) -/
theorem lemma_2 (a b : ℝ) : cost a b = cost b a := by
  sorry

end Example
