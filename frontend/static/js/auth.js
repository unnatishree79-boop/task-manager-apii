// Login / signup page logic.

// Already authenticated? Skip straight to the dashboard.
if (auth.isLoggedIn()) {
  window.location.href = "/dashboard/";
}

const loginForm = document.getElementById("login-form");
const signupForm = document.getElementById("signup-form");
const loginError = document.getElementById("login-error");
const signupError = document.getElementById("signup-error");

// Tab switching between the two forms.
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    const target = tab.dataset.target;
    document.querySelectorAll(".auth-form").forEach((f) => {
      f.classList.toggle("hidden", f.id !== target);
    });
    loginError.textContent = "";
    signupError.textContent = "";
  });
});

function setLoading(button, loading) {
  button.disabled = loading;
  button.dataset.label = button.dataset.label || button.textContent;
  button.textContent = loading ? "Please wait…" : button.dataset.label;
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginError.textContent = "";
  const button = loginForm.querySelector("button[type=submit]");
  setLoading(button, true);
  try {
    const data = await apiFetch("/login/", {
      method: "POST",
      authed: false,
      body: {
        username: loginForm.username.value.trim(),
        password: loginForm.password.value,
      },
    });
    auth.save(data.token, data.user);
    window.location.href = "/dashboard/";
  } catch (error) {
    loginError.textContent = formatApiError(error);
  } finally {
    setLoading(button, false);
  }
});

signupForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  signupError.textContent = "";
  const button = signupForm.querySelector("button[type=submit]");
  setLoading(button, true);
  try {
    const data = await apiFetch("/signup/", {
      method: "POST",
      authed: false,
      body: {
        username: signupForm.username.value.trim(),
        email: signupForm.email.value.trim(),
        password: signupForm.password.value,
      },
    });
    auth.save(data.token, data.user);
    window.location.href = "/dashboard/";
  } catch (error) {
    signupError.textContent = formatApiError(error);
  } finally {
    setLoading(button, false);
  }
});
