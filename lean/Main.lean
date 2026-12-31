import Offset

private def price (s : String) : Except String Int := do
  let some n := s.toNat? | throw "expected an integer price in ticks"
  if n == 0 then throw "prices must be positive"
  return Int.ofNat n

private def checkRow (line : String) : Except String Nat := do
  let [a, b, c, d, expected] := line.splitOn "\t"
    | throw "expected five tab-separated fields"
  let e₀ ← price a
  let e₁ ← price b
  let b₀ ← price c
  let b₁ ← price d
  unless ["0", "1", "2"].contains expected do throw "expected label 0, 1 or 2"
  if flat : e₁ = e₀ then throw "flat ETH update"
  else
    let computed := Offset.label e₀ e₁ b₀ b₁ flat
    unless expected == toString computed do
      throw s!"expected {expected}, computed {computed}"
    return computed

def main (args : List String) : IO Unit := do
  let [path] := args | throw (IO.userError "usage: lake exe replay PATH")
  let lines ← IO.FS.lines path
  if lines.isEmpty then throw (IO.userError "empty replay file")
  let mut reversals := 0
  for line in lines, i in [1:lines.size + 1] do
    match checkRow line with
    | .ok value => if value == 1 then reversals := reversals + 1
    | .error msg => throw (IO.userError s!"row {i}: {msg}")
  IO.println s!"Checked {lines.size} rows, {reversals} reversals."
