-- Rank stratification of a matrix phi : R^n -> R^m over a polynomial ring or a quotient of one.
-- On S_r = {p : rank phi(p) = r}, with its reduced structure, ker, im and coker of phi are vector
-- bundles of ranks n - r, r and m - r. S_r = V(I_(r+1)) \ V(I_r), where I_k is the ideal of k x k minors.
-- Returns (r, ideal of the closure of S_r) for every nonempty S_r. The points are those of an
-- algebraic closure. Usage: load "strata.m2"; printStrata phi

minorIdeal = (k, phi) -> if k == 0 then ideal 1_(ring phi) else minors(k, phi)

rankStrata = phi -> select(
    apply(0 .. min(numRows phi, numColumns phi), r ->
        (r, saturate(radical minorIdeal(r + 1, phi), minorIdeal(r, phi)))),
    (r, closure) -> closure != 1)

printStrata = phi -> for stratum in toList rankStrata phi do (
    (r, closure) := stratum;
    << "rank " << r << ": dim ker = " << numColumns phi - r << ", dim im = " << r
       << ", dim coker = " << numRows phi - r << "; stratum of dimension " << dim closure << endl;
    for P in decompose closure do << "    component " << toString trim P << endl)
