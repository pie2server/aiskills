<a name="top"></a>![Contributing to aiskills](assets/contributing-2.png)

[Home](README.md) · [All topics](README.md#browse-topics) · [Quality checklist](#what-we-look-for) · [Review process](#review-and-merge)

**New to GitHub?** Sign in and use the **Issues** tab at the top of the repository. An issue is a public message to the maintainers. You can suggest a resource there without editing any files.

The easiest way to help is to share one resource you’ve used. Tell us what you built or learned with it.

| What you have | Where to start |
| --- | --- |
| A useful link and two minutes | [Suggest a link](#suggest-a-link) |
| A dead URL, duplicate or wrong level | [Fix a listing](#fix-a-listing) |
| A link ready to add yourself | [Edit the catalog](#edit-the-catalog) |
| A walkthrough you wrote | [Write a guide](#write-a-guide) |

## Suggest a link

1. Open the relevant [topic](README.md#browse-topics) and choose the closest skill. Search the page for the title or URL first.
2. Select **Issues → New issue → Suggest a resource**. Paste the original URL and the skill page. If you're unsure about placement, tell us what the reader will learn.
3. Give your issue a title such as “Add a beginner tutorial for running Ollama”. Describe what you tried, costs and sign-in requirements. If you have no connection to the publisher, enter “None”. Click **Create** to send it.

For example, “I used this to connect a local model to a Python script. The first example prints a response without a cloud API key. You need Ollama running first.”

If you already opened an issue, you don't need to submit a pull request too.

## Fix a listing

Use **Issues → New issue → Report a catalog problem**. Include the skill page, the current title and what happened. For a moved page, include the replacement URL if you found one. For a duplicate, link both entries. A login prompt or regional block alone doesn't prove a page is gone.

Prefer a pull request? Correct the existing record in place. If moving it between skills, remove the old entry in the same change.

## What we look for

- Link directly to the original documentation, paper, repository, video or tutorial. Keep necessary identifiers such as a YouTube video ID. Remove referral codes and tracking parameters.
- Check the link in a signed-out browser. Explain any access limits in the issue or pull request. Never share temporary download links, credentials or private files.
- Choose one skill based on the main learning outcome. For example, a tutorial on building an MCP server belongs in AG-201 even if it uses a coding assistant.
- Use the publisher's title and public author credit. Avoid promotional claims, copied paywalled text and bulk link dumps. Your own work is welcome with disclosure.
- For a new topic or a large import, open a discussion in an issue first with a few examples and the gap they fill.

## Edit the catalog

This route is optional. A **fork** is your copy of the repository. A **branch** keeps your edits together. A **pull request** asks the maintainers to review and include them. If you prefer to skip these steps, [send a suggestion](#suggest-a-link).

Fork the repository and create a branch. Find the skill under [browse](browse/) and match its path under [resources](resources/). For example, [AG-101](browse/agents/ag-101.md) comes from [ag-101.json](resources/agents/ag-101.json).

Append one object to the `resources` array. Put a comma after the previous object. This example already exists in AG-101, so use your own URL.

```json
{
  "title": "Welcome to the Training Agents course · Hugging Face",
  "type": "Course",
  "url": "https://huggingface.co/learn/training-agents-course",
  "level": 1
}
```

| Field | Rule |
| --- | --- |
| `title` | Required. Use the original title. |
| `url` | Required. A unique, public HTTPS address. |
| `type` | Required. One of `Article`, `Course`, `Docs`, `Paper`, `Repo`, `Tool`, `Video`, `X`. |
| `level` | An integer from 1 to 4. Omit it if unsure. The entry will appear under Unrated. |
| `author` | Optional. Public name of the creator or organization. |

Choose the level by what the reader needs **before** starting.

| Level | Prerequisites |
| --- | --- |
| 1 · Beginner | Can follow along from a fresh start. |
| 2 · Intermediate | Knows the basic workflow and can adapt an example. |
| 3 · Advanced | Can debug a system or evaluate trade-offs independently. |
| 4 · Expert | Needs specialist knowledge to reproduce research or implement a complex method. |

From the repository root, run these commands with Python 3.10 or later. No packages are required.

```sh
python3 scripts/catalog.py
python3 scripts/catalog.py --check
git diff --stat
```

Commit the JSON, regenerated pages under `browse/` and any updated README count. The generator replaces manual edits to skill pages. The check catches malformed records, duplicate URL strings and stale pages. It doesn't visit external sites or detect every equivalent URL.

## Write a guide

1. Copy the [article template](articles/TEMPLATE.md) to `articles/<topic>/<short-title>.md`, for example `articles/agents/test-a-tool-call.md`. Use lowercase words separated by hyphens.
2. Write in English. Name the skill, intended reader and result. Include setup, costs, tested versions, a reproducible example and a way to tell whether it worked.
3. Credit sources and use only material you can share. Remove personal data and keys from examples and screenshots. Include a public byline if you want credit.
4. Add a relative link to the [article index](articles/README.md). Preview the Markdown on GitHub and repeat the steps from a clean setup.

For an article hosted elsewhere, submit its URL as an `Article` instead.

## Review and merge

Open a pull request against `main` with a focused title such as `Add an MCP debugging tutorial to AG-201`. Explain what you tested, link any related issue and disclose affiliations.

Maintainers check relevance, originality, access and placement. They may request a narrower change, suggest an existing skill or decline a duplicate. Respond by updating the same branch. A merge adds your contribution to this repository. Website publication is a separate step.

## Contribution terms

By submitting original work for inclusion, you agree to share it under [MIT + NO CLAUDE (MITNC-1.0)](LICENSE). Only submit work you have permission to license. For someone else's article or video, share the original link and credit the creator.

[Back to top](#top) · [Return to aiskills](README.md)
