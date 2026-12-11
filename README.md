# zendesk-utilities

Utilities for the Thunderbird Pro Zendesk instance (`tbpro.zendesk.com`).

## Download the shared macros

A macro is a saved set of ticket actions that an agent applies with one click. `scrape_macros.py` downloads all shared macros through a signed-in Firefox session, because we do not have Zendesk API access yet. The saved JSON has the structure of the official [Zendesk Macros API](https://developer.zendesk.com/api-reference/ticketing/business-rules/macros/).

1. If Firefox is not in `/Applications`, install the release version from [mozilla.org](https://www.mozilla.org/firefox/). The script uses this monthly release, not Firefox Nightly and not the Firefox build that Playwright downloads.

2. Sign in. A Firefox window opens. Sign in to Zendesk by hand. The script stops after it finds the session.

   ```sh
   uv run scrape_macros.py --login
   ```

3. Download the macros.

   ```sh
   uv run scrape_macros.py
   ```

The script writes one `<id>.json` file per macro and one `macros.json` file to `~/zendesk-data/macros`. It also writes all groups, deleted groups included, to `~/zendesk-data/groups/groups.json`. It keeps the browser session in `~/zendesk-data/firefox-profile`. These directories are not in iCloud Drive and not in this repository. If you give an `--out` or `--profile` directory inside this repository, `~/Documents`, `~/Desktop`, or `~/Library/Mobile Documents`, the script stops with an error.

For a trial run, add `--limit 3`. To rewrite all files, add `--force`. If the session expires, run `--login` again. For all options, run `uv run scrape_macros.py --help`.

## Search the macros

`macro_search.py` is a search web app for the downloaded macros. It runs only on this computer and reads the files in `~/zendesk-data`.

```sh
uv run macro_search.py --open
```

The app is at `http://127.0.0.1:8765/`. It searches the titles, descriptions, replies, and tags. The results change while you type. Open "Filter by tag" to filter the results by category, group, status, the ticket field that a macro changes, and Zendesk tag. The category is the text before the first `::` in the title, for example `Billing` in `Billing::Refund request`. You can select more than one tag. A macro must have one of the selected tags of each group. For example, the categories `Billing` and `Donation` and the status `active` show the active macros of both categories. Click a tag on a result to add it to the filter. The results show as a table, newest update first. With a search query, the best match is first. Click a column heading to sort the table, and click "List" to see the results with a part of the reply. Each result links to the macro in Zendesk Admin Center. Click the copy icon next to a title to copy the title. Click "Full text" below a result to see the whole reply, with the search words highlighted. Below a result, the line "Found in:" names the fields that have a search word: title, description, reply, or tags. For a match in the description or in the tags, the result also shows that text with the search words highlighted. After you download the macros again, restart the app.

## Share the search with colleagues

`macro_search.html` is the same search app as one HTML file. It runs in any modern browser on Windows, macOS, and Linux, with nothing to install.

1. Send your colleague the link to the [macro_search.html 1.6.0 release](https://github.com/thunderbird/zendesk-utilities/releases/tag/macro-search-html-v1.6.0). The colleague downloads `macro_search.html` from the release, and `macros.json` and `groups.json` from the shared Google Drive folder [`ZD_MACROS`](https://drive.google.com/drive/folders/16vRTVbH-IDPZE_tpkh2BtWpvYZ71bnMd?usp=drive_link). Only the team can open that folder. See "Share the two JSON files in a Drive folder" below.
2. The colleague opens `macro_search.html` in a browser. To do this, the colleague double-clicks the file, or drags it onto a browser window. The colleague can also open it from a terminal:

   | System | Firefox | Default browser |
   | --- | --- | --- |
   | macOS | `open -a Firefox macro_search.html` | `open macro_search.html` |
   | Linux | `firefox macro_search.html` | `xdg-open macro_search.html` |
   | Windows (Command Prompt) | `start firefox macro_search.html` | `start macro_search.html` |

3. The colleague drags the two JSON files onto the page, or chooses them with the file picker.
4. After a reload, the colleague must choose the two files again.

### Share the two JSON files in a Drive folder

To give the team the newest files, put them in a shared Google Drive folder. Share the folder by hand with the team members only. The files never go into this repository or into a GitHub release.

1. Install Google Drive for desktop, sign in, and create the shared folder.
2. After each download, run `uv run share_macros.py --dest "<path of the folder>"`. To skip the option, set the environment variable `MACRO_SHARE_DIR` to the path.
3. The colleagues open `macros.json` and `groups.json` from the Drive folder and load them into the search page.

The script copies `macros.json` and `groups.json` after it checks that both files are valid JSON. It does not create the folder. It refuses a folder in this repository, in `~/Documents`, in `~/Desktop`, or in iCloud.

If the colleague loads only `macros.json`, the page shows group IDs instead of group names. To add the names, the colleague chooses `groups.json` in the notice on the search page, or drags it onto the page. The search, the tag filters, and the view stay.

The page sends nothing over the network, and it keeps the macros only in memory. When the tab closes, the data is gone. The page shows when you exported the files, for example "Macros exported 2026-11-27 18:24 UTC". If the files are seven days old or older, the page also shows a warning, because macros can have a new title or reply in Zendesk since then. In the Firefox add-on, an "Apply" error for a title that Zendesk does not show also gives the date of the files. To send newer data, run `uv run scrape_macros.py` again.

## Use the search as a Firefox add-on

The Firefox add-on is the same search app as `macro_search.html`. Load `macros.json` and `groups.json` from the shared Google Drive folder [`ZD_MACROS`](https://drive.google.com/drive/folders/16vRTVbH-IDPZE_tpkh2BtWpvYZ71bnMd?usp=drive_link) into it. A pink magnifier button on the Firefox toolbar opens it in a new tab. Make the add-on:

```sh
uv run build_firefox_addon.py
```

The script writes the folder `~/zendesk-addon/firefox-addon-new` and the file `~/zendesk-addon/zendesk-macro-search-1.9.0.xpi`. The bottom of the add-on's search page shows the version and the git commit of the build, for example "Add-on 1.9.0, build da74c2d". "+changes" after the commit means that the build had add-on files with changes that were not committed.

To rebuild the folder each time git changes `main`, turn on the hooks of the repository once:

```sh
git config core.hooksPath githooks
```

After a `git pull`, `git merge`, or `git checkout` that changes the add-on files on `main`, the hook runs the build. A failed build prints a warning and does not stop git. Firefox loads the new files only after you click "Reload" in `about:debugging#/runtime/this-firefox`. Do not build the add-on into `~/Documents`, because macOS can stop Firefox from reading the files there, and the search page then stays empty. The add-on is not signed yet, so Firefox release and Beta do not install it. Signing is planned for 2027. Until then, use one of these methods:

1. In Firefox, open `about:debugging#/runtime/this-firefox`, click "Load Temporary Add-on", and choose `manifest.json` in `~/zendesk-addon/firefox-addon-new`. Firefox removes the add-on at the next restart.
2. In Firefox Developer Edition, Nightly, or ESR, set `xpinstall.signatures.required` to `false` in `about:config`. Then open `about:addons` and install the `.xpi` file with "Install Add-on From File".

The add-on has no permission to read websites, and it sends nothing over the network. On the load screen, the "Remember the files on this computer" checkbox is on by default. The add-on then keeps the loaded files in your Firefox profile, and the next tab shows the macros without a new load. To keep the files only in the open tab, clear the checkbox before you load them. The saved files are not encrypted, and they do not sync to other devices. A backup of your profile folder copies them. To remove them, click "Forget the files" below the results, or remove the add-on.

### Apply a macro to a ticket

1. On a ticket in the Zendesk agent web app, right-click in the "Public reply" or "Internal note" box, and choose "Find a macro". Alternatively, press Alt+Shift+M (Command+Shift+M on macOS).
2. The add-on shows the macro search in a small window. For a Thundermail ticket, the search starts with the Thundermail category selected. For a Thunderbird App Store Reviews ticket, it starts with the Thunderbird category. To search all macros, remove the category. Find the macro, and click "Apply".
3. The add-on chooses the macro in the "Apply macro" menu of the ticket, and the window closes. Zendesk applies the reply, the tags, and the fields of the macro. Zendesk saves nothing until you submit the ticket.

The add-on never submits a ticket. It gets access to the ticket tab only when you use the menu item or the shortcut, and it loses the access when the tab shows another page. To change the shortcut, open `about:addons`, click the gear button, and choose "Manage Extension Shortcuts".

The Zendesk menu shows no macro ID, so the add-on finds the macro by its title. If the title changed after your last download, the add-on shows a message, and you apply the macro by hand. Run `uv run scrape_macros.py` again to get the new titles.

## Create a new macro

`new_macro.py` creates a new macro that follows the team's macro creation process. You give the reply text, the brand, the name, and the description.

```sh
uv run new_macro.py --brand thundermail \
    --name "Thundermail::Accounts - Macro name" \
    --description "Use when ... Example ticket: #1234" \
    https://support.tb.pro/hc/en-us/articles/57205706556179-Does-Thundermail-support-POP3
```

### The reply text

The URL is the page with the reply text. It is not the template. Copy the address from the browser. You can give one of these sources:

- A Knowledge Base article on `support.tb.pro`. The script reads the article through your Zendesk session.
- Any other web page, for example a blog post. The script opens the page in Firefox and keeps only the main article text. It drops menus, headers, footers, scripts, and images.
- `--clipboard`: the text that you copied (macOS only). The script keeps the formatting and the links.
- `--file reply.html` or `--file reply.txt`: a file with the reply.

If a web page needs a sign-in, the script stops with an error. Then sign in one time in the script's Firefox profile, and run the command again:

```sh
uv run new_macro.py --sign-in https://example.com/page
```

### The template

You do not give the template. `--brand` selects it:

| `--brand` | Brand | Template |
|---|---|---|
| `thundermail` | Thundermail | 42980135784467, "Thundermail::Category::Subcategory::New macro template" |
| `tfa` | Thunderbird App Store Reviews | 50467223418771, "Thunderbird::Play Store Reviews::Macro Template (CLONE ME)" |
| `donors` | Donor Support | None. You must give `--template <macro ID>`. |

The macro ID is the number at the end of the macro address in Admin Center, for example `https://tbpro.zendesk.com/admin/workspaces/agent-workspace/macros/42980135784467`. The template must be in your local copy, so run `uv run scrape_macros.py` first. The new macro gets all the actions of the template, except the reply and the tag.

### What the script does

1. It lists similar macros. If one of them already covers the case, stop.
2. It removes `en-us` from Knowledge Base links. If the reply does not greet the requester, it adds the greeting of the template. To prevent this, add `--no-greeting`.
3. It writes a draft to `~/zendesk-data/drafts/` and checks it against the process rules. If there is a problem, it stops.
4. After you type `create`, it clones the template in Admin Center, fills in the form, and clicks Create. You can watch it in the Firefox window.
5. It downloads the new macro and compares it with the draft.

To stop before Admin Center, add `--dry-run`. After the script finishes, test the macro on a new ticket, delete the test ticket, and ask for a review. The script never changes or deletes an existing macro.

### The web app

`new_macro_app.py` prepares the same draft in a web app on this computer. It uses only the Python standard library, so it needs no Playwright and no Firefox profile.

```sh
uv run new_macro_app.py --open
```

The app opens at `http://127.0.0.1:8766`. Fill in the brand, the name, and the description. For the reply, paste plain text, paste HTML source, or give the URL of a public page. The app lists similar macros, checks the draft against the process rules, and writes a draft without problems to `~/zendesk-data/drafts/`.

The app never sends anything to Zendesk. You create the macro yourself:

1. Click "Open the clone of the template". Admin Center shows an unsaved copy of the template.
2. Copy the name, the description, and the reply from the app into the form. Copy the reply from the formatted box, so that the links stay.
3. Replace the template tag with the new tag.
4. Click Create, and test the macro as described above.

With the Firefox add-on, steps 2 and 3 are faster:

1. In the app, click "Copy the draft for the Firefox add-on".
2. Click "Open the clone of the template".
3. In the clone form, press Command+Shift+M on macOS or Alt+Shift+M on Windows and Linux. Alternatively, right-click the form, and choose "Fill in the copied macro draft".
4. The add-on fills in the name, the description, the reply, and the tag, and it shows what it filled in. It never clicks Create. Read the form, and click Create.

The add-on fills only the clone of the template in the draft. If it cannot fill a field, it tells you which field to copy by hand.

### Insert a macro reply in any text box

"Find a macro" also works outside Zendesk, for example in a forum reply or a chat message box. Right-click the text box, and choose "Find a macro", or press the same shortcut in the box. If you selected text, the search starts with it. Find the macro, and click "Insert". The add-on puts the reply of the macro into the box, as formatted text in a rich text box, and as plain text in a plain box or a code editor. Tags and fields of the macro apply only in Zendesk. Replace placeholders such as `{{ticket.requester.first_name}}` yourself.

### Draft a macro in the add-on

The add-on has its own draft page with the same rules as `new_macro_app.py`, so you need no Python and no terminal. It cannot read a URL. For a support article, use `new_macro_app.py`, or copy the article text.

1. Right-click a text box, for example the "Public reply" or "Internal note" box of a ticket, and choose "Create a macro draft from this text". To use only a part of the text, select that part first. A rich text box gives HTML, so that the links stay. Alternatively, click "New macro draft" below the search results.
2. The draft page opens with the text in the Reply box. Choose the brand, give the name and the description, and click "Check the draft".
3. The page shows the problems, the similar macros, and the tag. When the draft is ready, click "Open the clone of the template", and press Command+Shift+M (Alt+Shift+M on Windows and Linux) in the clone form. The add-on fills in the form. Read it, and click Create.

The draft page lists your last ten checked drafts under "Recent drafts". Click "Open" to continue a draft, or "Remove" to delete it. While "Remember the files on this computer" is selected, the add-on keeps these drafts in your Firefox profile, so they survive a restart, and "Forget the files" removes them with the macros. Without that setting, the add-on keeps them only until you close Firefox.

A ready draft has a "Download the draft" link. It saves the same JSON file as `new_macro_app.py` writes to `~/zendesk-data/drafts/`, which is the body for `POST /api/v2/macros`. Firefox saves it in your Downloads folder.

The app reads a URL as a signed-out visitor. If a page needs a sign-in, or builds its text with JavaScript, copy the text from your browser and paste it.

## Differences between the Python and JavaScript versions

The search and the draft rules exist twice: in Python for the maintainer, and in JavaScript for colleagues. Shared test cases in `test_cases/` make sure that both versions give the same results.

| | Python | JavaScript |
| --- | --- | --- |
| Search | `macro_search.py`: a server on 127.0.0.1 that reads `~/zendesk-data`. Restart it after a new download. | `macro_search.html`: one file with nothing to install. You load the two JSON files. The add-on uses the same page. |
| Search results | The same search, ranking, filters, highlights, and styles. | The same. |
| Saved files | The data stays in `~/zendesk-data`. | The HTML page keeps the files only in memory. The add-on remembers them in the Firefox profile, unless you clear "Remember the files". |
| Apply a macro to a ticket | No. | The add-on: "Find a macro" and "Apply" on a ticket. |
| Insert a reply in another text box | No. | The add-on: "Find a macro" and "Insert". |
| Reply source of a draft | Pasted text, pasted HTML, or the URL of a public page. | Pasted text or HTML, or the text box that you right-clicked. No URL. |
| Draft rules | `macro_rules.py` and `new_macro.py`. | `firefox_addon/macro_draft.js`, with the same results. |
| Saved drafts | `~/zendesk-data/drafts/`. | The last ten drafts in the Firefox profile, and "Download the draft". |
| Create the macro | `new_macro.py` can click Create in Admin Center. `new_macro_app.py` shows the values to copy. | The add-on fills in the clone form. You click Create. |

Small differences in the draft rules:

- The add-on has no URL field, so its message for a missing reply is "Paste the reply." The Python apps say "Give a URL or paste the reply."
- If the template is not in `macros.json`, the add-on asks for a newer `macros.json`, and the Python apps ask you to run `uv run scrape_macros.py`.
- Python compares titles with `casefold()`, and JavaScript with `toLowerCase()`. They differ only for a few letters, for example "ß".

## Tests

The tests use no browser and no network.

```sh
uv run python -m unittest
```

The tests of `macro_search.html` need a browser. They run in headless Firefox:

```sh
uv run --with playwright python -m unittest test_macro_search_html
```

The tests of the Firefox add-on install it as a temporary add-on in headless Firefox:

```sh
uv run --with websockets python -m unittest test_firefox_addon
```

After a change to the search rules, run `uv run test_cases/generate.py`. After a change to the draft rules, run `uv run test_cases/generate_draft.py`. Then read the diff of the JSON file, and change the other language.
