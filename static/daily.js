const monthLabel = document.querySelector("#month-label");
const calendarDays = document.querySelector("#calendar-days");
const calendarError = document.querySelector("#calendar-error");
const historyList = document.querySelector("#history-list");
const historyError = document.querySelector("#history-error");
const historyCount = document.querySelector("#history-count");
const noteKicker = document.querySelector("#note-kicker");
const noteTitle = document.querySelector("#note-title");
const listContainer = document.querySelector("#list-container");
const taskSummary = document.querySelector("#task-summary");
const saveStatus = document.querySelector("#save-status");
const addListForm = document.querySelector("#add-list-form");
const newListTitle = document.querySelector("#new-list-title");

let today = new Date();
let selectedDate = formatDate(today);
let displayedYear = today.getFullYear();
let displayedMonth = today.getMonth();
let lists = [];
const collapsedLists = new WeakSet();
let noteDates = new Set();
let loadSequence = 0;
let calendarLoadSequence = 0;
let historyLoadSequence = 0;
let saveQueue = Promise.resolve();
let editorEnabled = false;

function formatDate(day) {
  const year = day.getFullYear();
  const month = String(day.getMonth() + 1).padStart(2, "0");
  const date = String(day.getDate()).padStart(2, "0");
  return `${year}${month}${date}`;
}

function parseDate(value) {
  return new Date(
    Number(value.slice(0, 4)),
    Number(value.slice(4, 6)) - 1,
    Number(value.slice(6, 8))
  );
}

function setSaveStatus(message, isError = false) {
  saveStatus.textContent = message;
  saveStatus.classList.toggle("is-error", isError);
}

function setEditorEnabled(enabled) {
  editorEnabled = enabled;
  for (const control of addListForm.querySelectorAll("input, button")) {
    control.disabled = !enabled;
  }
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.error || `Request failed (${response.status}).`);
  }
  return payload;
}

function renderCalendar() {
  const monthStart = new Date(displayedYear, displayedMonth, 1);
  const gridStart = new Date(displayedYear, displayedMonth, 1 - monthStart.getDay());
  const activeMonth = `${displayedYear}-${String(displayedMonth + 1).padStart(2, "0")}`;
  monthLabel.textContent = monthStart.toLocaleDateString(undefined, {
    month: "long",
    year: "numeric"
  });
  calendarDays.replaceChildren();

  for (let index = 0; index < 42; index += 1) {
    const day = new Date(gridStart);
    day.setDate(gridStart.getDate() + index);
    const value = formatDate(day);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "calendar-cell";
    button.setAttribute("aria-label", day.toLocaleDateString(undefined, {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric"
    }));
    button.setAttribute("aria-pressed", String(value === selectedDate));
    button.textContent = String(day.getDate());
    if (`${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}` !== activeMonth) {
      button.classList.add("outside-month");
    }
    if (value === formatDate(today)) {
      button.classList.add("is-today");
    }
    if (value === selectedDate) {
      button.classList.add("is-selected");
    }
    if (noteDates.has(value)) {
      button.classList.add("has-note");
      button.setAttribute("aria-label", `${button.getAttribute("aria-label")}, note saved`);
    }
    button.addEventListener("click", () => selectDate(value));
    calendarDays.append(button);
  }
}

function renderHistory() {
  const days = [...noteDates].sort((first, second) => second.localeCompare(first));
  historyCount.textContent = String(days.length);
  historyList.replaceChildren();
  if (days.length === 0) {
    const empty = document.createElement("p");
    empty.className = "history-empty";
    empty.textContent = "Your saved notes will show up here.";
    historyList.append(empty);
    return;
  }

  for (const value of days) {
    const day = parseDate(value);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "history-day";
    if (value === selectedDate) {
      button.classList.add("is-selected");
    }
    button.setAttribute("aria-current", value === selectedDate ? "date" : "false");
    const weekday = document.createElement("span");
    weekday.className = "history-weekday";
    weekday.textContent = day.toLocaleDateString(undefined, { weekday: "short" });
    const dateLabel = document.createElement("span");
    dateLabel.className = "history-date";
    dateLabel.textContent = day.toLocaleDateString(undefined, {
      month: "short",
      day: "numeric"
    });
    const year = document.createElement("span");
    year.className = "history-year";
    year.textContent = day.getFullYear() === today.getFullYear() ? "" : String(day.getFullYear());
    button.append(weekday, dateLabel, year);
    button.addEventListener("click", () => selectDate(value));
    historyList.append(button);
  }
}

async function loadCalendar() {
  const year = displayedYear;
  const month = displayedMonth;
  const requestSequence = ++calendarLoadSequence;
  calendarError.hidden = true;
  try {
    const result = await fetchJson(`/api/month?year=${year}&month=${month + 1}`);
    if (requestSequence !== calendarLoadSequence) {
      return;
    }
    const selectedDay = parseDate(selectedDate);
    const otherMonths = [...noteDates].filter((value) => {
      const day = parseDate(value);
      return day.getFullYear() !== year || day.getMonth() !== month;
    });
    noteDates = new Set([...otherMonths, ...result.notes]);
    if (selectedDay.getFullYear() === year && selectedDay.getMonth() === month) {
      noteDates.add(selectedDate);
    }
    renderCalendar();
    renderHistory();
  } catch (error) {
    if (requestSequence !== calendarLoadSequence) {
      return;
    }
    calendarError.textContent = `Calendar couldn't load: ${error.message}`;
    calendarError.hidden = false;
  }
}

async function loadHistory() {
  const requestSequence = ++historyLoadSequence;
  historyError.hidden = true;
  try {
    const result = await fetchJson("/api/history");
    if (requestSequence !== historyLoadSequence) {
      return;
    }
    noteDates = new Set(result.notes);
    if (lists.length > 0) {
      noteDates.add(selectedDate);
    }
    renderHistory();
    renderCalendar();
  } catch (error) {
    if (requestSequence !== historyLoadSequence) {
      return;
    }
    historyError.textContent = `History couldn't load: ${error.message}`;
    historyError.hidden = false;
  }
}

function renderNoteHeading() {
  const day = parseDate(selectedDate);
  noteKicker.textContent = day.toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    year: "numeric"
  });
  noteTitle.textContent = day.toLocaleDateString(undefined, {
    month: "long",
    day: "numeric"
  });
  document.title = `${noteTitle.textContent} · Daily Notes`;
}

function saveLists() {
  const savedDate = selectedDate;
  const snapshot = lists.map((item) => ({
    title: item.title,
    tasks: item.tasks.map((task) => ({ ...task }))
  }));
  setSaveStatus("Saving…");
  saveQueue = saveQueue
    .catch(() => {})
    .then(() => fetchJson(`/api/note?date=${savedDate}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lists: snapshot })
    }))
    .then(() => {
      noteDates.add(savedDate);
      renderHistory();
      renderCalendar();
      if (selectedDate === savedDate) {
        setSaveStatus("Saved");
      }
    })
    .catch((error) => {
      if (selectedDate === savedDate) {
        setSaveStatus(`Couldn't save: ${error.message}`, true);
      }
    });
}

function renderLists() {
  listContainer.replaceChildren();
  listContainer.setAttribute("aria-busy", String(!editorEnabled));
  const taskTotal = lists.reduce((total, item) => total + item.tasks.length, 0);
  const remaining = lists.reduce(
    (total, item) => total + item.tasks.filter((task) => !task.done).length,
    0
  );
  taskSummary.textContent = `${remaining} / ${taskTotal} left`;

  if (lists.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-lists";
    empty.textContent = "No lists yet. Add one with a heading below.";
    listContainer.append(empty);
    return;
  }

  lists.forEach((item, listIndex) => {
    const card = document.createElement("section");
    card.className = "list-card";
    const header = document.createElement("div");
    header.className = "list-card-heading";
    const title = document.createElement("h3");
    const isExpanded = !collapsedLists.has(item);
    const toggleButton = document.createElement("button");
    toggleButton.type = "button";
    toggleButton.id = `toggle-list-${listIndex}`;
    toggleButton.className = "list-toggle";
    toggleButton.setAttribute("aria-expanded", String(isExpanded));
    toggleButton.setAttribute("aria-controls", `list-content-${listIndex}`);
    toggleButton.setAttribute(
      "aria-label",
      `${isExpanded ? "Collapse" : "Expand"} ${item.title} list`
    );
    const listTitle = document.createElement("span");
    listTitle.className = "list-title";
    listTitle.textContent = item.title;
    const toggleIcon = document.createElement("span");
    toggleIcon.className = "list-toggle-icon";
    toggleIcon.setAttribute("aria-hidden", "true");
    toggleIcon.textContent = isExpanded ? "⌄" : "›";
    toggleButton.append(listTitle, toggleIcon);
    toggleButton.addEventListener("click", () => {
      if (collapsedLists.has(item)) {
        collapsedLists.delete(item);
      } else {
        collapsedLists.add(item);
      }
      renderLists();
      listContainer.querySelector(`#toggle-list-${listIndex}`)?.focus();
    });
    title.append(toggleButton);
    const actions = document.createElement("div");
    actions.className = "list-card-actions";
    const remainingCount = document.createElement("span");
    remainingCount.className = "list-remaining";
    const left = item.tasks.filter((task) => !task.done).length;
    remainingCount.textContent = `${left} left`;
    const removeListButton = document.createElement("button");
    removeListButton.type = "button";
    removeListButton.className = "remove-list";
    removeListButton.disabled = !editorEnabled;
    removeListButton.setAttribute(
      "aria-label",
      `Delete ${item.title} list and its ${item.tasks.length} tasks`
    );
    removeListButton.textContent = "Delete";
    removeListButton.addEventListener("click", () => {
      const taskWord = item.tasks.length === 1 ? "task" : "tasks";
      if (!window.confirm(`Delete "${item.title}" and its ${item.tasks.length} ${taskWord}?`)) {
        return;
      }
      lists.splice(listIndex, 1);
      renderLists();
      saveLists();
    });
    actions.append(remainingCount, removeListButton);
    header.append(title, actions);

    const taskList = document.createElement("ul");
    taskList.className = "task-list";
    const listContent = document.createElement("div");
    listContent.className = "list-card-content";
    listContent.id = `list-content-${listIndex}`;
    listContent.hidden = !isExpanded;
    if (item.tasks.length === 0) {
      const empty = document.createElement("li");
      empty.className = "empty-list";
      empty.textContent = "No tasks in this list yet.";
      taskList.append(empty);
    }

    item.tasks.forEach((task, taskIndex) => {
      const taskRow = document.createElement("li");
      taskRow.className = "task-item";
      if (task.done) {
        taskRow.classList.add("is-complete");
      }

      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.checked = task.done;
      checkbox.disabled = !editorEnabled;
      checkbox.setAttribute("aria-label", `Mark ${task.text} as ${task.done ? "not done" : "done"}`);
      checkbox.addEventListener("change", () => {
        lists[listIndex].tasks[taskIndex].done = checkbox.checked;
        renderLists();
        saveLists();
      });

      const label = document.createElement("span");
      label.className = "task-label";
      label.textContent = task.text;

      const removeButton = document.createElement("button");
      removeButton.type = "button";
      removeButton.className = "remove-task";
      removeButton.disabled = !editorEnabled;
      removeButton.setAttribute("aria-label", `Remove ${task.text}`);
      removeButton.textContent = "Remove";
      removeButton.addEventListener("click", () => {
        lists[listIndex].tasks.splice(taskIndex, 1);
        renderLists();
        saveLists();
      });

      taskRow.append(checkbox, label, removeButton);
      taskList.append(taskRow);
    });

    const addTaskForm = document.createElement("form");
    addTaskForm.className = "add-task-form";
    const label = document.createElement("label");
    label.className = "sr-only";
    label.htmlFor = `new-task-${listIndex}`;
    label.textContent = `Add a task to ${item.title}`;
    const addIcon = document.createElement("span");
    addIcon.className = "add-icon";
    addIcon.setAttribute("aria-hidden", "true");
    addIcon.textContent = "+";
    const input = document.createElement("input");
    input.id = `new-task-${listIndex}`;
    input.name = "task";
    input.type = "text";
    input.maxLength = 500;
    input.placeholder = "Add something to this list…";
    input.autocomplete = "off";
    input.disabled = !editorEnabled;
    const submit = document.createElement("button");
    submit.type = "submit";
    submit.disabled = !editorEnabled;
    submit.textContent = "Add";
    addTaskForm.append(label, addIcon, input, submit);
    addTaskForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const text = input.value.trim();
      if (!text) {
        input.focus();
        return;
      }
      lists[listIndex].tasks.push({ text, done: false });
      renderLists();
      saveLists();
      listContainer.querySelector(`#new-task-${listIndex}`)?.focus();
    });

    listContent.append(taskList, addTaskForm);
    card.append(header, listContent);
    listContainer.append(card);
  });
}

async function loadNote() {
  const requestedDate = selectedDate;
  const requestSequence = ++loadSequence;
  setEditorEnabled(false);
  lists = [];
  renderLists();
  setSaveStatus("Loading…");
  try {
    await saveQueue;
    const result = await fetchJson(`/api/note?date=${requestedDate}`);
    if (requestSequence !== loadSequence) {
      return;
    }
    lists = result.lists;
    setEditorEnabled(true);
    noteDates.add(requestedDate);
    renderNoteHeading();
    renderLists();
    renderHistory();
    renderCalendar();
    setSaveStatus("Saved");
  } catch (error) {
    if (requestSequence !== loadSequence) {
      return;
    }
    setSaveStatus(`Couldn't load: ${error.message}`, true);
  }
}

function selectDate(value) {
  selectedDate = value;
  const day = parseDate(value);
  displayedYear = day.getFullYear();
  displayedMonth = day.getMonth();
  renderNoteHeading();
  renderHistory();
  renderCalendar();
  loadNote();
  loadCalendar();
}

function changeMonth(offset) {
  const nextMonth = new Date(displayedYear, displayedMonth + offset, 1);
  displayedYear = nextMonth.getFullYear();
  displayedMonth = nextMonth.getMonth();
  renderCalendar();
  loadCalendar();
}

function updateCurrentDay() {
  const currentDay = new Date();
  if (formatDate(currentDay) === formatDate(today)) {
    return;
  }
  const previousToday = formatDate(today);
  today = currentDay;
  if (selectedDate === previousToday) {
    selectDate(formatDate(today));
  } else {
    renderCalendar();
    renderHistory();
  }
}

setEditorEnabled(false);

document.querySelector("#previous-month").addEventListener("click", () => changeMonth(-1));
document.querySelector("#next-month").addEventListener("click", () => changeMonth(1));
document.querySelector("#today-button").addEventListener("click", () => {
  selectDate(formatDate(today));
});

addListForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const title = newListTitle.value.trim();
  if (!title) {
    newListTitle.focus();
    return;
  }
  lists.push({ title, tasks: [] });
  newListTitle.value = "";
  renderLists();
  saveLists();
  newListTitle.focus();
});

renderNoteHeading();
renderCalendar();
renderLists();
renderHistory();
loadNote();
loadCalendar();
loadHistory();
window.setInterval(updateCurrentDay, 30_000);
