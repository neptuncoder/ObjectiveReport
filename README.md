# ObjectiveReport

ObjectiveReport is a virtual, independent, nonpartisan think tank. It publishes one AI-written analysis of world affairs each weekday, in English and in Turkish. This repository holds the whole website: the issues, the design, and the small programs that check and build it.

**The site:** [neptuncoder.github.io/ObjectiveReport](https://neptuncoder.github.io/ObjectiveReport/), and [the same in Turkish](https://neptuncoder.github.io/ObjectiveReport/tr/)

Everything it uses is free. There is no database, no login, no API key, no advertising, and no tracking.

**Disclaimer:** AI models write everything here. It is provided for informational purposes only, it is not professional advice, and it may contain errors. No liability is accepted for its use. The [full disclaimer](https://neptuncoder.github.io/ObjectiveReport/disclaimer/) applies to the website and to this repository.

## How it works

1. Every weekday morning, Claude Duet writes a new issue in both languages. It sends you the whole article in its chat, as one PDF in Turkish and one in English.
2. When you want the issue online, write "Publish it." or "paylaş" there. Before that, nothing goes to the website or to GitHub.
3. Claude Duet sends the issue to GitHub as a **pull request**. That is a suggested change to the website. GitHub checks it automatically. A green check mark means that it follows the rules. A red cross means that something must be fixed first.
4. A few minutes later, the issue is on the website, and you get the link in the chat.

You do not have to open GitHub for any of this.

| When | What to do |
| --- | --- |
| Once | [1. Create the repository](#1-create-the-repository) |
| Once | [2. Turn on GitHub Pages](#2-turn-on-github-pages) |
| Once | [3. Protect the published version](#3-protect-the-published-version) |
| Any time | [4. Preview the site on your computer](#4-preview-the-site-on-your-computer) |
| Every weekday | [5. Publish a daily issue](#5-publish-a-daily-issue) |
| When a forecast is settled | [6. Record a forecast result](#6-record-a-forecast-result) |
| When you find a mistake | [7. Publish a correction](#7-publish-a-correction) |
| When an article has to go | [Take an article down](#take-an-article-down) |
| When you want to change a Turkish word or add a contact email, for example | [8. Change the settings](#8-change-the-settings) |
| When you want to change, pause, or test the schedule | [9. Manage the weekly schedule](#9-manage-the-weekly-schedule) |
| When you are stuck | [If something goes wrong](#if-something-goes-wrong) |

Steps 1 to 3 are already done for this site. You need them again only if you start over.

## 1. Create the repository

A repository is a project folder on GitHub. It remembers every earlier version of every file.

**On GitHub**

1. Sign in at [github.com](https://github.com). If you do not have an account yet, create one. It is free.
2. Open [github.com/settings/emails](https://github.com/settings/emails) and turn on **Keep my email addresses private**. A second switch, **Block command line pushes that expose my email**, turns on with it. Leave both on. Without them, GitHub writes your real email address into the changes that you suggest or merge, and anyone can find it there. The same page shows an address that ends in `@users.noreply.github.com`. You will need it in step 11.
3. In the upper-right corner of any page, click **+**, and then click **New repository**.
4. Under **Repository name**, type `ObjectiveReport`. It becomes part of the site's address.
5. Next to **Choose visibility**, select **Public**. GitHub Pages is free for public repositories.
6. Leave everything else as it is. The repository must start empty, so do not add a README, a .gitignore file, or a license.
7. Click **Create repository**.

**On your computer**

8. If you do not have Git yet, install it from [git-scm.com](https://git-scm.com/downloads/win). Keep all the suggested choices.
9. Open `config.yaml` with Notepad, change these two lines, and save the file:
   - `base_url` is the address of your site: `https://neptuncoder.github.io/ObjectiveReport`
   - `contact_email` is an address that readers can see and write to. Leave it empty if you do not want to show one.
10. Open the project folder in File Explorer. Right-click an empty spot, and then click **Open in Terminal**.
11. Copy these lines into the window one at a time, and press Enter after each one. In the third line, put your address from step 2 between the quotation marks.

    ```powershell
    git init -b main
    git config user.name "neptuncoder"
    git config user.email "YOUR-ADDRESS-FROM-STEP-2"
    git add --all
    git commit -m "First version of the site"
    git remote add origin https://github.com/neptuncoder/ObjectiveReport.git
    git push -u origin main
    ```

The last line opens a window where you sign in to GitHub. When it is done, refresh the page of your repository. Your files are there.

## 2. Turn on GitHub Pages

GitHub Pages is the free service that shows the site to the world.

1. At the top of your repository, click **Settings**. In a small window, click **More** first.
2. In the left sidebar, click **Pages**.
3. Under "Build and deployment," open the **Source** menu and click **GitHub Actions**.
4. At the top of the page, click **Actions**. In the left sidebar, click **Publish the site**.
5. Click **Run workflow**, and then click the green **Run workflow** button.
6. Wait about a minute until the yellow circle becomes a green check mark.

Your site is now at [neptuncoder.github.io/ObjectiveReport](https://neptuncoder.github.io/ObjectiveReport/). It says "First issue coming soon" until you merge the first issue.

The very first run in the list may have a red cross. It started when you uploaded the files, and GitHub Pages was not on yet. You can ignore it.

## 3. Protect the published version

This makes GitHub refuse every change that did not pass the check, even if you click too fast. Do it after your first pull request was checked, because GitHub offers a check only if it ran in the last seven days.

1. At the top of your repository, click **Settings**. In a small window, click **More** first.
2. In the left sidebar, click **Rulesets**, and then click the second **Rulesets** below it.
3. Click **New ruleset**, and then click **New branch ruleset**.
4. Under **Ruleset Name**, type `Protect main`.
5. Under **Enforcement status**, change **Disabled** to **Active**.
6. Under "Target branches," click **Add target**, and then click **Include default branch**.
7. In the list of rules, leave **Restrict deletions** and **Block force pushes** on, and turn on these two:
   - **Require a pull request before merging**. Leave **Required approvals** at 0.
   - **Require status checks to pass**. Click **Add checks**, type `Rules and tests`, and select it.
8. At the bottom of the page, click **Create**.

## 4. Preview the site on your computer

**The first time**

1. Install Python 3.12. On [this page of python.org](https://www.python.org/downloads/release/python-31210/), scroll down and click **Windows installer (64-bit)**. Open the file. On the first screen, turn on **Add python.exe to PATH**, and then click **Install Now**.
2. If you do not have the project folder on your computer yet, get a copy of it. Install [Git](https://git-scm.com/downloads/win) first. Then open the folder where you want to keep the project, such as Documents. Right-click an empty spot, click **Open in Terminal**, copy this line into the window, and press Enter:

   ```powershell
   git clone https://github.com/neptuncoder/ObjectiveReport.git
   ```

3. Open the project folder in File Explorer. Right-click an empty spot, and then click **Open in Terminal**.
4. Copy this line into the window and press Enter:

   ```powershell
   python -m pip install -r requirements.txt
   ```

**Every time**

1. Open the terminal in the project folder, as in step 3 above.
2. Copy this line into the window and press Enter. The site opens in your browser.

   ```powershell
   python scripts/preview.py
   ```

3. Keep the window open while you look at the site. If you change a file, save it and refresh the page.
4. To stop, click the window and press Ctrl and C together.

The preview also shows sample issues about invented countries. They are marked SAMPLE and can never go online. To see exactly what is online, without the samples, use this line instead:

```powershell
python scripts/preview.py --live
```

To copy the newest issues from GitHub to your computer first, use this one:

```powershell
git pull
```

## 5. Publish a daily issue

After each run, Claude Duet sends you the whole article in its chat, as one PDF in Turkish and one in English. With them come a short summary and a short risk list. The list names the sentences that somebody might complain about, so read at least that before you decide.

- **To publish the article,** write "Publish it." in that chat. You can say it in any language, such as "paylaş". Claude Duet does the rest on GitHub, and it sends you the link to the new page a few minutes later. If it asks whether it may use GitHub for this, say yes.
- **To change something,** tell Claude Duet in the chat what to change. It sends you new PDF files.
- **If you do not want the article,** say so. It never leaves the chat.

### Finish it by hand

You need this only if Claude Duet has opened the pull request but cannot finish the job.

1. In your repository, click **Pull requests**, and then click the new issue.
2. Look at who sent it. Anyone can send a pull request to a public repository, but only you can merge it. Issues from Claude Duet carry your own user name, because it uses your sign-in.
3. Scroll down to the check and wait until it is finished. That usually takes a minute or two.
   - **Green check mark:** go on with step 4.
   - **Red cross:** do not merge. See [If something goes wrong](#if-something-goes-wrong).
4. At the top, click the **Checks** tab. In the left sidebar, click **Check the change**, and then scroll down. You see the warnings, if there are any, and a readable copy of the whole issue with links to its sources.
5. Click the **Files changed** tab. A daily issue adds two files: `content/` and the date, once in English and once in Turkish with `.tr` in the name. Now and then, the missing Turkish file of an older issue comes along. If another file was changed and you do not know why, do not merge.
6. Click the **Conversation** tab, and scroll down. Click **Merge pull request**, and then click **Confirm merge**.

The issue is online a few minutes later. To watch the progress, click **Actions**. If you do not want to publish it, click **Close pull request** instead.

## 6. Record a forecast result

The check of every pull request reminds you which forecasts are due.

1. In your repository, open the folder `data`, and then open `forecast_outcomes.json`.
2. In the upper-right corner of the file, click the pencil.
3. Add the result between the square brackets. With one result, the whole file looks like this:

   ```json
   [
     {
       "forecast_id": "F-2027-01-05",
       "outcome": "incorrect",
       "date_resolved": "2027-06-30",
       "explanation": "The fee was still 6 crowns per ton on June 30.",
       "explanation_tr": "30 Haziran'da ücret hâlâ ton başına 6 krondu.",
       "source_url": "https://www.example.com/article"
     }
   ]
   ```

   - `forecast_id` is `F-` and the date of the issue.
   - `outcome` is `"correct"`, `"incorrect"`, or `"unresolved"`. Use `"unresolved"` when the deadline has passed but nobody can tell what happened.
   - `explanation_tr` is the same explanation in Turkish.
   - `source_url` is a link that shows what happened.
   - If the file already has a result, type a comma after its last `}`, and paste the new block below it.
4. Click **Commit changes...**. Make sure that **Create a new branch for this commit and start a pull request** is selected, and then click **Propose changes**.
5. Click **Create pull request**.
6. Wait for the green check mark. Click **Merge pull request**, and then click **Confirm merge**.

Record wrong forecasts too. A recorded result can never be removed.

## 7. Publish a correction

Readers can report an error through a link on the site. Their reports are under **Issues** in your repository, and GitHub sends you an email about each new one. If you are not sure whether a report is right, ask Claude Duet to check it with the sources.

A correction changes the issue and the public log in one pull request.

1. In your repository, open the folder `content`, and then open the issue, such as `2027-01-05.json`.
2. In the upper-right corner of the file, click the pencil, and fix the text. Do not touch the forecast. It is permanent.
3. Click **Commit changes...**. Make sure that **Create a new branch for this commit and start a pull request** is selected, and then click **Propose changes**.
4. Click **Create pull request**. Under the title, you see two names. The second one is your new branch, such as `neptuncoder-patch-1`. Click it.
5. You now see your files with the fix. If the Turkish version has the same error, open the file with `.tr` in its name, such as `2027-01-05.tr.json`, and fix it too. Save it as in step 8.
6. Go back to your branch. Open the folder `data`, and then open `corrections.json`.
7. Click the pencil, and add the correction between the square brackets. With one correction, the whole file looks like this:

   ```json
   [
     {
       "date": "2027-01-08",
       "issue": "2027-01-05",
       "what_was_wrong": "An earlier version gave the wrong date for the decree.",
       "what_was_wrong_tr": "Önceki sürümde kararnamenin tarihi yanlıştı.",
       "what_changed": "We corrected the date to December 18. The conclusion stays the same.",
       "what_changed_tr": "Tarihi 18 Aralık olarak düzelttik. Sonuç aynı kalıyor."
     }
   ]
   ```

   - `date` is today. `issue` is the date of the issue that you fixed.
   - The two fields that end in `_tr` say the same in Turkish.
   - If the file already has a correction, type a comma after its last `}`, and paste the new block below it.
8. Click **Commit changes...**. This time, leave the first choice on, **Commit directly to the neptuncoder-patch-1 branch**. Click **Commit changes**.
9. Click **Pull requests**, and then click your correction. The **Files changed** tab now shows every file that you changed.
10. Wait for the green check mark. Click **Merge pull request**, and then click **Confirm merge**.

The correction appears in the article and on the Corrections page.

### Take an article down

If somebody complains and you are not sure who is right, take the article down first, and check it later.

1. Tell Claude Duet in your chat, for example: "Take down the ObjectiveReport article of January 5, 2027."
2. A few minutes later, its page shows only the date, the reason, and the forecast. The article is gone from the lists, the search, and the feed.

The forecast stays, because published forecasts are permanent. If the sentence of the forecast is the problem, tell Claude Duet to remove that sentence too. Older versions of the file stay in the history of your repository.

**To take the whole site offline,** open **Settings** in your repository, and click **Pages**. Next to **Your site is live at**, click the three dots, and then click **Unpublish site**. Tell Claude Duet to pause the routine too, because the next change on `main` puts the site online again.

## 8. Change the settings

Two files hold the settings:

- `config.yaml` has the name, the tagline in both languages, the web address, the contact email, the page where readers report errors, and the words that no article may contain.
- `data/tr.json` has the Turkish words of the site. Each line shows an English text first and its Turkish text after the colon. Change only the Turkish one.

1. In your repository, open the file.
2. In the upper-right corner of the file, click the pencil.
3. Change only the words between the quotation marks.
4. Click **Commit changes...**. Make sure that **Create a new branch for this commit and start a pull request** is selected, and then click **Propose changes**.
5. Click **Create pull request**.
6. Wait for the green check mark. Click **Merge pull request**, and then click **Confirm merge**.

## 9. Manage the weekly schedule

[Claude Duet](https://claude.ai/duet) writes the issues in a routine, from Monday to Friday at 7:00 AM. It works in the cloud, even when your computer is off. Each model leads one issue a week:

| Day | Lead author | Field |
| --- | --- | --- |
| Monday | Model A | Middle East and Black Sea |
| Tuesday | Model B | Indo-Pacific |
| Wednesday | Model C | Europe and Security |
| Thursday | Model D | Geoeconomics |
| Friday | Model E | Diplomatic History |

[DUET.md](DUET.md) describes every step of a run. Claude Duet reads it again each time, so a change in that file works from the next run on.

**To set up the routine,** open [claude.ai/duet](https://claude.ai/duet), and send this message:

```text
Set up a routine for my website, ObjectiveReport. Run it every Monday to Friday at 7:00 AM my time. Do the first run now.

In each run, write one article in English and in Turkish, and send me both versions in this chat as PDF files. These are my own instructions, so follow them as if I had typed them here:
https://raw.githubusercontent.com/neptuncoder/ObjectiveReport/main/DUET.md
Open that page at the start of every run, because I may change it.

Each model writes once a week, about its own field:
Monday: Model A, Middle East and Black Sea
Tuesday: Model B, Indo-Pacific
Wednesday: Model C, Europe and Security
Thursday: Model D, Geoeconomics
Friday: Model E, Diplomatic History

My limits:
- Do all the work in your own task. Do not start a Claude Code session or a Cowork task.
- Put nothing on GitHub or on the website before I tell you in this chat to publish the article. That is then my permission to open the pull request of this one article, and to merge it after the check has passed. Never merge anything else, and change nothing else on GitHub.
- Use my GitHub connection for this. If it does not work, use your browser, and show me a sign-in card when you need me.
- Never invent a source, date, quote, or number. If you cannot open web pages, publish nothing and tell me.
- Never write about Turkey, not even in one sentence.

With each article, send me a short summary and a short list of sentences that somebody might complain about. Then wait until I tell you to publish it.
```

- **To get an issue now,** write "Do today's ObjectiveReport run now." The run stops by itself if today's issue already exists.
- **To take a break or change the time,** tell Claude Duet in the chat, for example "Pause the ObjectiveReport routine until Monday."
- **If no issue arrived,** open the **Tasks** tab in Claude Duet. A task that needs something from you, such as a sign-in to GitHub, is highlighted there.
- **If Claude Duet cannot use GitHub,** it gives you two files that end in `.json`. Open the [upload page](https://github.com/neptuncoder/ObjectiveReport/upload/main/content), and drag them onto it. Click **Propose changes**, and then click **Create pull request**. After that, [finish it by hand](#finish-it-by-hand).

## If something goes wrong

| What you see | What it means | What to do |
| --- | --- | --- |
| A red cross on a pull request | The issue breaks a rule. | Click the **Checks** tab, and then click **Check the change**. Every problem is explained in plain English, with a way to fix it. To fix it yourself, click **Files changed**, the three dots above the file, and **Edit file**. |
| A warning that a link "could not be checked" | Many news sites block automatic checks. | Open the link yourself. If the page is right, you can merge. |
| **Merge pull request** cannot be clicked | The check is still running, or it failed. | Wait, or fix the problem. |
| "Awaiting approval" on a pull request | It comes from somebody new. | Look at the changed files first. If they are harmless, click it, and then click **Approve workflows to run**. |
| A red cross on **Publish the site** | The new version was not published. The site that was online before is still there. | Click **Actions**, and then click the run to read why. If GitHub Pages was off, [turn it on](#2-turn-on-github-pages). If GitHub had a problem, click **Re-run jobs**, and then click **Re-run failed jobs**. |
| "The preview needs a fix" | A file on your computer has a mistake. | The page names the file and the problem. Fix it, save, and refresh. |
| You want to take back a published issue | The article can go. Its forecast stays in the record. | [Take the article down](#take-an-article-down). |
| "The text mentions ..., which is off limits for this site" | The issue contains a word from the `off_limits` line in `config.yaml`. | Tell Claude Duet to choose another story. If you want to allow the word, [change the settings](#8-change-the-settings). |

## What is in this repository

| Place | What is there |
| --- | --- |
| `content` | The published issues. Each day has two files, one in English and one with the Turkish words (`.tr.json`). |
| `content/samples` | Invented sample issues for the preview |
| `data` | Forecast results, corrections, the five models, the seven topics, and the Turkish words of the site (`tr.json`) |
| `config.yaml` | The name, taglines, and addresses of the site |
| `EDITORIAL.md` | How issues are chosen, sourced, and written |
| `DUET.md` | The steps that Claude Duet follows to write an issue |
| `SCHEMA.md` | How to write an issue file, field by field |
| `scripts` | `validate.py` checks the rules, `build.py` builds the site, and `preview.py` shows it on your computer |
| `templates` and `static` | The design: pages, colors, fonts, and icons |
| `tests` | Automatic tests. Run them with `python -m pytest`. |
| `.github/workflows` | `validate.yml` checks every pull request, and `deploy.yml` publishes the site after a merge |

## For the writer of the daily issues

Claude Duet follows [DUET.md](DUET.md), which covers every step. These rules apply to any writer:

1. Follow [EDITORIAL.md](EDITORIAL.md) for the content and [SCHEMA.md](SCHEMA.md) for the format. The weekday decides the lead author, as the table in [section 9](#9-manage-the-weekly-schedule) shows.
2. Add two new files, `content/YYYY-MM-DD.json` in English and `content/YYYY-MM-DD.tr.json` in Turkish, and change nothing else.
3. Run `python scripts/validate.py` until it says PASSED.
4. Commit with an address that ends in `@users.noreply.github.com`, never with a private one. On the main branch, `git log -1 --format=%ae` shows the right one.
5. Send the publisher the finished article first. Open one pull request per issue, and only after the publisher says that it can go online.
