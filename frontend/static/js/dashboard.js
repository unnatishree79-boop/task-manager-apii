// Dashboard logic: list, create, complete, delete, filter, and search tasks.

// Gatekeeper: no token means no dashboard.
if (!auth.isLoggedIn()) {
  window.location.href = "/";
}

const taskList = document.getElementById("task-list");
const emptyState = document.getElementById("empty-state");
const listError = document.getElementById("list-error");
const addForm = document.getElementById("add-task-form");
const addError = document.getElementById("add-error");
const searchInput = document.getElementById("search-input");
const greeting = document.getElementById("greeting");

let currentStatus = ""; // "" = all
let currentSearch = "";

const user = auth.getUser();
if (user && greeting) greeting.textContent = `Signed in as ${user.username}`;

// --- Logout ---------------------------------------------------------------
document.getElementById("logout-btn").addEventListener("click", async () => {
  try {
    await apiFetch("/logout/", { method: "POST" });
  } catch (_) {
    // Even if the request fails, drop local creds and return to login.
  } finally {
    auth.clear();
    window.location.href = "/";
  }
});

// --- Filters --------------------------------------------------------------
document.querySelectorAll(".filter-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentStatus = btn.dataset.status;
    loadTasks();
  });
});

// --- Search (stretch goal, debounced) -------------------------------------
let searchTimer;
searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    currentSearch = searchInput.value.trim();
    loadTasks();
  }, 300);
});

// --- Load + render --------------------------------------------------------
async function loadTasks() {
  listError.textContent = "";
  const params = new URLSearchParams();
  if (currentStatus) params.set("status", currentStatus);
  if (currentSearch) params.set("search", currentSearch);
  const query = params.toString();
  try {
    const data = await apiFetch(`/tasks/${query ? `?${query}` : ""}`);
    // PageNumberPagination wraps results in {count, next, previous, results}.
    const tasks = Array.isArray(data) ? data : data.results;
    renderTasks(tasks);
  } catch (error) {
    listError.textContent = formatApiError(error);
  }
}

function renderTasks(tasks) {
  taskList.replaceChildren();
  emptyState.classList.toggle("hidden", tasks.length > 0);
  for (const task of tasks) {
    taskList.appendChild(buildTaskRow(task));
  }
}

// Build each row with createElement + textContent (never innerHTML) so a
// task title like "<img onerror=...>" can never inject script — XSS-safe.
function buildTaskRow(task) {
  const row = document.createElement("li");
  row.className = `task priority-${task.priority} status-${task.status}`;
  if (task.is_overdue) row.classList.add("overdue");

  const main = document.createElement("div");
  main.className = "task-main";

  const title = document.createElement("span");
  title.className = "task-title";
  title.textContent = task.title;
  main.appendChild(title);

  const meta = document.createElement("div");
  meta.className = "task-meta";
  meta.append(
    badge(task.priority_display, `pill priority-${task.priority}`),
    badge(task.status_display, `pill status-${task.status}`),
    badge(formatDue(task.due_date, task.is_overdue), "pill due")
  );
  main.appendChild(meta);

  if (task.description) {
    const desc = document.createElement("p");
    desc.className = "task-desc";
    desc.textContent = task.description;
    main.appendChild(desc);
  }

  const actions = document.createElement("div");
  actions.className = "task-actions";

  if (task.status !== "completed") {
    const completeBtn = document.createElement("button");
    completeBtn.className = "btn btn-complete";
    completeBtn.textContent = "✓ Complete";
    completeBtn.addEventListener("click", () => completeTask(task.id, completeBtn));
    actions.appendChild(completeBtn);
  }

  const deleteBtn = document.createElement("button");
  deleteBtn.className = "btn btn-delete";
  deleteBtn.textContent = "✕ Delete";
  deleteBtn.addEventListener("click", () => deleteTask(task.id, deleteBtn));
  actions.appendChild(deleteBtn);

  row.append(main, actions);
  return row;
}

function badge(text, className) {
  const span = document.createElement("span");
  span.className = className;
  span.textContent = text;
  return span;
}

function formatDue(iso, overdue) {
  const date = new Date(iso);
  const label = date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
  return overdue ? `Overdue · ${label}` : `Due ${label}`;
}

// --- Create ---------------------------------------------------------------
addForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  addError.textContent = "";
  const button = addForm.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    await apiFetch("/tasks/", {
      method: "POST",
      body: {
        title: addForm.title.value.trim(),
        description: addForm.description.value.trim(),
        due_date: new Date(addForm.due_date.value).toISOString(),
        priority: addForm.priority.value,
        status: addForm.status.value,
      },
    });
    addForm.reset();
    await loadTasks(); // refresh from the server (source of truth)
  } catch (error) {
    addError.textContent = formatApiError(error);
  } finally {
    button.disabled = false;
  }
});

// --- Complete -------------------------------------------------------------
async function completeTask(id, button) {
  button.disabled = true;
  try {
    await apiFetch(`/tasks/${id}/complete/`, { method: "PATCH" });
    await loadTasks();
  } catch (error) {
    listError.textContent = formatApiError(error);
    button.disabled = false;
  }
}

// --- Delete ---------------------------------------------------------------
async function deleteTask(id, button) {
  if (!window.confirm("Delete this task?")) return;
  button.disabled = true;
  try {
    await apiFetch(`/tasks/${id}/`, { method: "DELETE" });
    await loadTasks();
  } catch (error) {
    listError.textContent = formatApiError(error);
    button.disabled = false;
  }
}

// Initial load.
loadTasks();
