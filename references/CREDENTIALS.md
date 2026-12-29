# Credentials & configuration

**Never commit `config.toml`, `.env`, or any key.** `config.toml` is gitignored.

The tool looks for credentials in this order (first value wins):

1. Environment variables: `RULE34_USER_ID`, `RULE34_API_KEY`, `E621_USERNAME`, `E621_API_KEY`.
2. A file named by `MEDIA_SEARCH_CONFIG`.
3. `config.toml` next to `video_radar.py`.
4. `~/.config/media-search-playbook/config.toml`.

The expected layout is in `config.example.toml` (repo root). media-hunter's layout
(`[sites.rule34]` / `[sites.e621]`) is also accepted.

## rule34.xxx — required for the rule34 source

1. Register / log in at <https://rule34.xxx>.
2. Open <https://rule34.xxx/index.php?page=account&s=options>.
3. Find **API Access Credentials**. If `api_key` is empty, tick **Generate New Key?** and click **Save**.
4. Copy `user_id` and `api_key` into `config.toml`:

   ```toml
   [rule34]
   user_id = "..."
   api_key = "..."
   ```

Official API notes: <https://api.rule34.xxx/>. The API requires `user_id` + `api_key`;
rate limits apply and keys can be revoked. Do not share the key.

## e621 — optional

Search works anonymously as long as you send a descriptive User-Agent (the script does).
For an account (higher limits, account-only fields) put your e621 username and API key in
`config.toml` under `[e621]`, or set `E621_USERNAME` / `E621_API_KEY`. API keys live in your
e621 account settings.

## E-Hentai / ExHentai — not required by this toolkit

`roundup.py` only formats JSON that you already have (for example from a search tool that
queries E-Hentai); it needs no credentials.

If you later add ExHentai access yourself, remember the three cookies are
`ipb_member_id`, `ipb_pass_hash` and `igneous`. `igneous=mystery` means the account does
not have ExHentai access yet (new accounts may need to wait for approval). Keep cookies
local — `ipb_pass_hash` is equivalent to your password.
