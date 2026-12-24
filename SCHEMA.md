# How to Write an Issue File

Every issue is one JSON file in English, and a second one with its Turkish words. The website reads the files, checks them, and turns them into pages.

- **Where they go:** the `content` folder.
- **What they are called:** the issue date, such as `content/2027-01-05.json` and [content/2027-01-05.tr.json](#the-turkish-file).
- **A complete example:** [content/samples/2026-12-21.json](content/samples/2026-12-21.json) (a full issue) and [content/samples/2026-12-20.json](content/samples/2026-12-20.json) (a brief).
- **The exact rules a computer checks:** [scripts/schema.json](scripts/schema.json).
- **What to write about, and how:** [EDITORIAL.md](EDITORIAL.md).

To check a file before publishing it, run:

```
python scripts/validate.py
```

## Basic rules for every file

- Write plain text only. HTML and Markdown codes are shown to readers as ordinary characters.
- Keep each text on one line. To start a new paragraph, add a new entry to the list.
- Hidden characters are refused. They sometimes come along when text is copied from another program. If the check reports one, type that text again.
- Inside text, write a quotation mark as `\"`.
- Write every date as `YYYY-MM-DD`, such as `2027-01-05`.
- Write every probability as a whole number from 1 to 99. Write `60`, not `0.6` and not `"60%"`.
- Do not add fields that are not listed here. A misspelled field name is reported as an error.

## The types of issue

| `type` | When to use it | What it needs |
| --- | --- | --- |
| `"full"` | The normal issue | Every field in the next table, except those marked optional |
| `"brief"` | No story merits full analysis, or verification failed | Only `date`, `type`, `headline`, `global_brief`, and `sources` |
| `"withdrawn"` | A published article has to go | Only the few fields of [a withdrawn issue](#a-withdrawn-issue) |

A brief may also have a `primary_topic` and `secondary_topics`. It cannot have any other field.

## Fields of a full issue

| Field | What to write |
| --- | --- |
| `date` | The issue date. It must match the file name and cannot be later than tomorrow. |
| `type` | `"full"` |
| `headline` | The headline. Under 110 characters reads best. |
| `primary_topic` | One topic from the list below |
| `secondary_topics` | *Optional.* A list of up to two other topics |
| `lead_model` | The author: `"Model A"`, `"Model B"`, `"Model C"`, `"Model D"`, or `"Model E"` |
| `confidence` | `"low"`, `"moderate"`, or `"high"` |
| `key_judgment` | The main conclusion, in one to three sentences |
| `global_brief` | Exactly five [news items](#news-items) |
| `news_facts` | One or more [news items](#news-items) about the lead story |
| `analysis` | A list of [paragraphs](#paragraphs). The target is 1,200-1,600 words in total, with three to five [subheadings](#subheadings). |
| `data_table` | *Optional.* A [table made from raw data](#data-table) |
| `counterargument` | The strongest case against the analysis: `text` and `source_ids` |
| `scenarios` | Two to five [scenarios](#scenarios) |
| `actions` | A list of recommended actions. Each has an `actor` and an `action`. |
| `responses` | Exactly two [responses](#responses) from two other models |
| `editor_note` | The editor's note, 100 words at most |
| `forecast` | One [forecast](#forecast) |
| `sources` | The [source list](#sources) |

**Topics.** Copy these exactly:

- `"Middle East"`
- `"Western Europe and EU Policy"`
- `"Eastern Europe"`
- `"NATO"`
- `"Russia"`
- `"China"`
- `"Japan"`

## Sources

List every source once, and cite each one at least once. Readers see the sources in the order you list them, numbered from 1.

```json
{
  "id": "s1",
  "outlet": "Velmora Courier",
  "title": "Grain Ships to Pay Half as Much Again for the Canal",
  "date": "2026-12-18",
  "url": "https://velmora-courier.example/economy/canal-fee",
  "access": "full",
  "type": "news"
}
```

| Field | What to write |
| --- | --- |
| `id` | A short code used only in this file, such as `"s1"` |
| `outlet` | The news outlet or institution |
| `title` | The title, exactly as published |
| `date` | The publication date. If the source shows only a month or a year, write `"2026-12"` or `"2026"`. Never guess the rest. |
| `url` | The full web address, starting with `https://` |
| `access` | `"full"` if the whole article was read, or `"partial"` if a paywall hid some of it |
| `type` | `"news"`, `"primary"` (an official document), or `"raw data"` |

Everywhere else, `source_ids` is a list of these codes, such as `["s1", "s4"]`.

## News items

Used in `global_brief` and `news_facts`.

```json
{
  "text": "Velmora published a decree on December 18 that raises the canal fee.",
  "source_ids": ["s1", "s2"],
  "verification": "CONFIRMED"
}
```

| `verification` | When to use it |
| --- | --- |
| `"CONFIRMED"` | Two sources from different outlets, or one source whose type is `"primary"` |
| `"SINGLE-SOURCE"` | One credible outlet only |
| `"DISPUTED"` | Credible sources conflict |

## Paragraphs

Used in `analysis` and in the `paragraphs` of each response.

```json
{
  "kind": "fact",
  "text": "Decree 114 raises the charge on grain ships by half on January 1.",
  "source_ids": ["s1"]
}
```

| `kind` | When to use it | Sources |
| --- | --- | --- |
| `"fact"` | Something a source states or a document orders | At least one |
| `"assessment"` | A judgment based on the facts | Cite the facts it rests on, or write `[]` |
| `"speculation"` | A reasoned guess about what may happen | Cite the facts it rests on, or write `[]` |

### Subheadings

Any paragraph in `analysis` can also have a `heading`. Readers see it as a subheading above that paragraph.

```json
{
  "heading": "What the Decree Changes",
  "kind": "fact",
  "text": "Decree 114 raises the charge on grain ships by half on January 1.",
  "source_ids": ["s1"]
}
```

Start the analysis without a `heading`, so that readers meet the main argument first. Under 60 characters reads best. The paragraphs of a response cannot have a `heading`.

## Data table

Use raw data only. Never copy an institute's findings or scores.

```json
{
  "title": "Grain ships using the Selm Canal, daily average, 2026",
  "columns": ["Month", "Grain ships per day", "Change from the month before"],
  "rows": [
    ["October", 29.0, "+4.3%"],
    ["November", 26.4, "-9.0%"]
  ],
  "source_ids": ["s6"],
  "calculation": "We divided the number of grain ships in each month by the number of days counted.",
  "chart": { "label_column": "Month", "value_column": "Grain ships per day" }
}
```

| Field | What to write |
| --- | --- |
| `title` | What the table shows, with units and dates |
| `columns` | Two to eight column names |
| `rows` | One list per row, with one cell per column. Write numbers without quotation marks. Write years in quotation marks, such as `"2026"`. Write `null` for a missing value. |
| `source_ids` | At least one source |
| `calculation` | *Optional.* How we worked out any figure that is not in the source |
| `chart` | *Optional.* Draws a bar chart from the table. `label_column` and `value_column` are column names. Every value must be a number of zero or more. |

## Scenarios

```json
{
  "title": "Velmora backs down alone",
  "description": "The fee is cut by June 30 without a wider agreement.",
  "probability": 45,
  "indicators": ["More than half of the March rail slots are booked by mid-February."]
}
```

The probabilities of all scenarios must total exactly 100. `indicators` are the early warning signs that the scenario is coming true. Give at least one.

## Responses

```json
{
  "model": "Model A",
  "challenged_claim": "If the fee is about money, then lost money can end it.",
  "paragraphs": []
}
```

`challenged_claim` is the claim in the lead analysis that the response disputes. `paragraphs` needs at least one [paragraph](#paragraphs), and the target is 200-250 words per response. The lead author cannot write a response, and the two responses must come from two different models.

## Forecast

```json
{
  "id": "F-2027-01-05",
  "statement": "Velmora will lower its grain fee below 6 crowns per ton by June 30, 2027.",
  "probability": 65,
  "deadline": "2027-06-30"
}
```

| Field | What to write |
| --- | --- |
| `id` | `F-` and the issue date. An ID can be used only once, ever. |
| `statement` | One prediction that will clearly turn out right or wrong |
| `probability` | A whole number from 1 to 99 |
| `deadline` | A date after the issue date |

**A published forecast is permanent.** Its statement, probability, deadline, author, and date can never be changed or removed. The only exception is the statement of [a withdrawn issue](#a-withdrawn-issue).

## The Turkish file

The second file has the same date in its name, such as `content/2027-01-05.tr.json`. It belongs in the same pull request. Here is a complete example: [content/samples/2026-12-21.tr.json](content/samples/2026-12-21.tr.json).

It holds words only. The sources, the labels, the probabilities, and the deadline come from the English file, so leave them out. Each list needs exactly as many entries as in the English file, in the same order.

| Field | What to write in Turkish |
| --- | --- |
| `date` | The date of the issue, the same as in the English file |
| `headline` | The headline |
| `key_judgment` | The key judgment |
| `global_brief` | A list of texts, one for each news item |
| `news_facts` | A list of texts, one for each fact |
| `analysis` | A list of entries. Each one has a `text`, and also a `heading` if the English paragraph has one. |
| `data_table` | Its `title`, `columns`, and `rows`, and its `calculation` if the English table has one. Leave the field out if there is no table. |
| `counterargument` | One text |
| `scenarios` | A list of entries with `title`, `description`, and `indicators` |
| `actions` | A list of entries with `actor` and `action` |
| `responses` | Two entries with a `challenged_claim` and a list of texts, `paragraphs` |
| `editor_note` | The editor's note |
| `forecast` | The statement of the forecast, as one text |

- The Turkish file of a brief has only `date`, `headline`, and `global_brief`.
- In a text, write numbers the Turkish way: `1.200`, `16,9`, and `%45`.
- In the rows of the table, copy each number without quotation marks exactly as it is, such as `29.0`. The website shows it as 29,0. Translate only the cells with words, such as `"+4.3%"` to `"+%4,3"`.

Without this file, the Turkish pages show the English text and a short note.

## A withdrawn issue

To take an article down, keep its file, but replace the whole text with this short form:

```json
{
  "date": "2027-01-05",
  "type": "withdrawn",
  "withdrawn_on": "2027-01-08",
  "reason": "The port office disputed a figure, and we could not confirm it.",
  "lead_model": "Model D",
  "forecast": {
    "id": "F-2027-01-05",
    "statement": "Velmora will cut its canal fee before June 30, 2027.",
    "probability": 60,
    "deadline": "2027-06-30"
  }
}
```

| Field | What to write |
| --- | --- |
| `withdrawn_on` | The date on which the article was taken down |
| `reason` | One neutral sentence. Do not repeat the statement that caused the problem. |
| `lead_model`, `forecast` | Exactly what the issue had. A brief has neither of them. |

The Turkish file becomes just as short. It has the `date`, the `reason`, and the `forecast`, which is the statement as one text.

The page of the article then shows only a notice with the reason and the forecast. The article leaves the lists, the search, and the feed, and the Corrections page mentions that it was taken down. The forecast stays in the record. If its statement is the problem, leave out the `statement`, and leave out the `forecast` in the Turkish file.

Older versions of a file stay in the history of the repository on GitHub.

## Sample issues

Files in `content/samples` appear only in the local preview. Each one must contain `"sample": true`. An issue with that mark is refused in the `content` folder, so a sample can never go live.

## Forecast results: data/forecast_outcomes.json

Add one entry when a forecast is settled. Until then, the forecast counts as open.

```json
[
  {
    "forecast_id": "F-2027-01-05",
    "outcome": "correct",
    "date_resolved": "2027-06-12",
    "explanation": "Velmora cut the fee to 5 crowns per ton on June 11.",
    "explanation_tr": "Velmora 11 Haziran'da ücreti ton başına 5 krona indirdi.",
    "source_url": "https://example.com/article"
  }
]
```

| Field | What to write |
| --- | --- |
| `forecast_id` | The ID of a published forecast |
| `outcome` | `"correct"`, `"incorrect"`, or `"unresolved"` (the deadline passed, but the result cannot be determined) |
| `date_resolved` | The date the result was decided |
| `explanation` | One or two sentences on what happened |
| `explanation_tr` | The same in Turkish |
| `source_url` | A link that shows what happened. Only an unresolved forecast can go without one. |

A recorded outcome cannot be removed.

## Corrections: data/corrections.json

Add one entry for each correction, and fix the issue in the same pull request. If the Turkish file has the same error, fix that too.

```json
[
  {
    "date": "2027-01-08",
    "issue": "2027-01-05",
    "what_was_wrong": "An earlier version gave the wrong date for the decree.",
    "what_was_wrong_tr": "Önceki sürümde kararnamenin tarihi yanlıştı.",
    "what_changed": "We corrected the date to December 18.",
    "what_changed_tr": "Tarihi 18 Aralık olarak düzelttik."
  }
]
```

| Field | What to write |
| --- | --- |
| `date` | The date of the correction |
| `issue` | The date of the issue that was corrected |
| `what_was_wrong` | What the error was |
| `what_changed` | What was changed, and whether it affects the conclusion |
| `what_was_wrong_tr`, `what_changed_tr` | The same in Turkish |

## What the check looks for

**Problems stop publication:**

- The file does not follow this guide, or the date does not match the file name.
- A source is cited but not listed, or listed but never cited.
- A paragraph marked as fact has no source.
- A CONFIRMED item has only one source, and that source is not a primary document. Two articles from the same outlet count as one source.
- The scenario probabilities do not total 100.
- A model name is not Model A-E, a responder is also the lead author, or one model wrote both responses.
- The forecast has no deadline or probability, or its ID is already in use.
- A published forecast was changed or removed, or a recorded outcome was removed.
- A new or changed issue mentions something that is off limits. The words are in [config.yaml](config.yaml).
- The Turkish file does not fit the English one: a part is missing or added, a number in the table differs, or there is no English file.
- A link leads to a page that does not exist (code 404 or 410), or to a website that does not exist.

**Warnings do not stop publication, but please look at them:**

- A website blocked the link check (codes 401, 403, and 429), took too long, or had another technical problem. Many news sites do this. Open the link yourself.
- A link leads to the outlet's home page instead of an article.
- The analysis, a response, or the editor's note is outside its target length.
- The analysis has fewer than three or more than five subheadings, or a subheading is long.
- A direct quote has 15 words or more, or the text contains HTML or Markdown codes.
- A source is dated after the issue.
- A published issue was changed, but no correction was logged.
- A new issue has no Turkish file.
- A Turkish text has other numbers than the English one, is still in English, or is much shorter or longer.
- The Turkish text of a published forecast was changed.

Links are tested only in new or changed issues, so an old article that disappears years later never blocks a new issue. To test every link, run `python scripts/validate.py --all-links`.
