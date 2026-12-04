# Portfolio data (private, encrypted)

This repository holds portfolio-tracker data for
[investing-tools](https://github.com/blueMaxDJ/investing-tools). **Keep it private.**

- `data/*.enc`: holdings, history, reports and settings. Every file is encrypted
  (AES-256-GCM, with the key wrapped by RSA-4096). The files can't be read without the private key.
- `inbox/*.enc`: new holdings uploaded from the web page or `tracker.py remote-send`,
  encrypted with `public_key.pem`. The daily job moves them into `data/`.
- `public_key.pem`: encrypts uploads. It is not secret, and it can't decrypt anything.
- `.github/workflows/daily.yml`: runs on weekdays after the US market close and after each upload. It decrypts
  the data on GitHub's runner, re-prices the holdings, sends your email or Telegram message,
  then encrypts the data and commits it. Logs show no balances or holdings.

The private key exists in two places only: the Actions secret `DATA_KEY` and
your own backup (`secrets/data_key.pem` in your portfolio folder).

What the encryption protects against: someone who sees this repo's files, for example
if it's made public by mistake, or through a leaked clone or read token.
What it doesn't protect against: someone who takes over your GitHub account, since they
could run a workflow that uses `DATA_KEY`. Use 2FA on GitHub.
