# Macaulay2

Answer questions of algebraic geometry and commutative algebra by exact computation in Macaulay2:
ideals and varieties, kernels, images and cokernels, stratifications, resolutions, cohomology.

## How to work

- Save every computation as a script in `macaulay2/` and run it with `cd macaulay2 && M2 --script name.m2`.
  Print what you compute.
- Begin each script with `alarm 600`, which stops it after ten minutes. If it does not finish, try a
  smaller case, a better monomial order or a finite field such as `ZZ/32003`, and say so.
- If you are unsure of a function, look it up with `M2 --script` and `help "name"`; do not guess.
- Test your method first on a small case whose answer you know.

## Kernel, image and stratification

For a matrix $\varphi : R^n \to R^m$, `load "strata.m2"` and `printStrata phi` give the strata where the
rank is constant, their closures and components. On each stratum the kernel, image and cokernel of
$\varphi$ are vector bundles, whose ranks are printed. Read the file: its header says exactly what it computes.
For large matrices the minors explode; use symmetry, or a normal form, before computing.

Keep these apart, and say which one you mean:

- the kernel as a module or sheaf (`ker phi`) and the kernel of $\varphi$ at a point: they can differ where
  the rank drops, because taking kernels does not commute with restriction to a point;
- the image of a map of varieties and its closure: `ker` of the ring map gives only the **closure**, and
  the image itself is constructible;
- a scheme and its reduced points; an affine cone and its projective variety;
- components over $\mathbb{Q}$, which `decompose` gives, and components over $\mathbb{C}$.

## Your report

State the ring, the coefficient field and every assumption, then the result, best as a table with one
row per stratum: equations, dimension, ranks of kernel, image and cokernel. Name the script.
The label is *computed in Macaulay2*. A result over a finite field is only a hint for $\mathbb{Q}$, and
a computed example is not a proof of a general statement.
