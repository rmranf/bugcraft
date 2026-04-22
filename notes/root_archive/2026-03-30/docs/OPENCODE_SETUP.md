# OpenCode Setup

This project now includes a root-level `opencode.json`.

## Included project config

- File: `opencode.json`
- Enabled providers:
  - `openai`
  - `google-vertex`
- Project instructions:
  - `README.md`

## OpenAI setup

If you want GPT models in OpenCode:

1. Start OpenCode in this project.
2. Run:

```bash
opencode auth login
```

3. Select `OpenAI`.
4. Log in with ChatGPT Plus/Pro or enter an API key.
5. Then pick a model with:

```bash
/models
```

## Gemini setup

OpenCode docs currently document Gemini access through Google Vertex AI.

Set the required environment variables before starting OpenCode:

```powershell
$env:GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
$env:VERTEX_LOCATION="global"
$env:GOOGLE_APPLICATION_CREDENTIALS="C:\path\to\service-account.json"
```

Then start OpenCode and pick a Gemini model with:

```bash
/models
```

Alternative auth path:

- Use `gcloud auth application-default login` instead of `GOOGLE_APPLICATION_CREDENTIALS`.

## Notes

- If a provider does not appear, check auth with:

```bash
opencode auth list
```

- If you want, we can next add a project-specific preferred model list once you decide which GPT and Gemini models you want to default to.
