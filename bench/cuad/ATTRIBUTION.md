# Attribution

The files in `contracts/` and `labels.json` come from the Contract
Understanding Atticus Dataset (CUAD) v1 by The Atticus Project, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Source: <https://github.com/TheAtticusProject/cuad>. Paper: Hendrycks et al.,
"CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review",
<https://arxiv.org/abs/2103.06268>.

Changes: we selected 20 contracts, renamed them (see `manifest.csv`), and broke
long lines at spaces. No words were changed. `labels.json` contains the
passages that CUAD marks for each of our ten questions. An empty list means that
nothing is marked.
