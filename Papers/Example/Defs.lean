import Mathlib

/-! Definitions for the example "paper". Delete `Papers/Example` and `sources/example` once your own paper
has claims (docs/1-setup.md). -/
namespace Example

/-- The cost of matching points `a` and `b`. -/
def cost (a b : ℝ) : ℝ := (a - b) ^ 2

end Example
