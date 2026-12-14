# dailynotes
Daily notes app


Prompt:
I want you to create a daily notes app. The purpose of this app is to keep a todo list.
The daily notes app will have a left pane with a calendar widget. The default will be the current date.
On the right will be the note. The note will have a header and a checkbox list of things to do
Once an item on the list is checked, there will be a strikethrough on that item.
On the turn of the next day, a new list is generated off the old one where the checked items do not carry over.
The list will be persisted as a markdown under the folder notes and in the format YYYYMMDD.md

## Run the app

The app uses Python's standard library and does not need additional packages. In PowerShell, from the project folder, run:

```powershell
python app.py
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser. Press `Ctrl+C` in PowerShell to stop the server.

Choose a day from the calendar or the history column to open its note. Each day's note can contain multiple named lists; add a heading in the "Add another list…" field, then add tasks within that list. Select a list heading to expand or collapse it. Check tasks to mark them complete, use **Remove** to delete an individual task, or **Delete** to remove a whole list and its tasks. Tasks are saved in `notes\YYYYMMDD.md` as Markdown headings and checkbox items.

When you first open a day with no note, the app creates it from the most recent earlier note. It carries forward unchecked tasks under their original list headings; completed tasks stay in the earlier day's note.

## Run the tests

```powershell
python -m unittest discover -s tests -v
```

The suite covers Markdown persistence and rollover, API-level task/list deletion, and rendering contracts for the calendar, history column, named lists, responsive layout, and completed-task styling.
