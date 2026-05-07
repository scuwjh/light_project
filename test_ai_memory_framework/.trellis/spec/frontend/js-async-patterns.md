# JS Async Patterns

> Concurrent request handling, race condition protection, and state management patterns for vanilla JS SPAs.

---

## Pattern: Progressive Rendering (Fire-and-Forget per Request)

When firing multiple independent API requests in parallel, **do not use `Promise.all`** if you want results to appear as they arrive. Use individual `.then()` chains that update the DOM immediately per response.

### Wrong — waits for all, then renders everything at once
```javascript
const results = await Promise.all(modes.map(mode => fetch(...)));
// All results arrive together; UI is blank until the slowest request finishes
renderAll(results);
```

### Correct — each result renders as soon as it arrives
```javascript
// Render skeleton cards first
container.innerHTML = modes.map(mode => skeletonCard(mode)).join('');

modes.forEach(mode => {
  fetch('/api/retrieve', { ... })
    .then(r => r.json())
    .then(data => updateCard(mode, data))   // updates immediately on arrival
    .catch(err => updateCard(mode, null, err))
    .finally(oneDone);
});
```

Use `data-mode` attributes on skeleton cards so each `.then()` can locate and replace the right card:

```javascript
function updateCard(mode, data, err) {
  const card = container.querySelector(`[data-mode="${CSS.escape(mode)}"]`);
  if (!card) return;
  card.outerHTML = renderCard(mode, data, err);
}
```

Note: `card.outerHTML = html` replaces the element in place. The old `card` reference becomes detached after assignment, which is fine since it is not used afterwards.

---

## Pattern: Request ID for Stale Response Protection

When a user action (e.g., clicking a message) can be repeated before prior requests complete, increment a counter and discard responses that belong to an older request.

```javascript
let state = {
  retrieveReqId: 0,   // incremented on each new batch of retrieve calls
};

function runRetrieveAll(index) {
  const reqId = ++state.retrieveReqId;   // capture current ID

  modes.forEach(mode => {
    fetch(...)
      .then(data => {
        if (reqId !== state.retrieveReqId) return;  // stale — discard
        updateCard(mode, data);
      });
  });
}
```

Also apply this guard to the `finally` block if it controls loading indicators:
```javascript
function oneDone() {
  pending--;
  if (pending === 0 && reqId === state.retrieveReqId) {
    spinner.className = 'loading';  // only hide spinner for current batch
  }
}
```

---

## Pattern: Session Switch Race Protection

When an async request is tied to a session key, validate the session has not changed before applying the result:

```javascript
async function selectSession(key) {
  state.activeSessionKey = key;
  state.retrieveReqId++;  // invalidate any in-flight retrieve for old session

  const res = await fetch(`/api/sessions/${encodeURIComponent(key)}/messages`);
  if (state.activeSessionKey !== key) return;  // user switched session mid-flight
  state.messages = await res.json();
  renderMessageList();
}
```

Apply the same guard after long-running LLM fetch requests:
```javascript
const capturedKey   = state.activeSessionKey;
const capturedIndex = state.selectedMsgIndex;

const data = await fetchLlmComparison(...);
if (state.activeSessionKey !== capturedKey || state.selectedMsgIndex !== capturedIndex) return;
renderComparison(data);
```

---

## Pattern: In-Flight Lock for Expensive Actions

For buttons that trigger slow requests (LLM calls, etc.), use a boolean lock to prevent double-submission:

```javascript
let state = {
  chatInFlight: false,
};

fetchBtn.addEventListener('click', async () => {
  if (state.chatInFlight) return;       // guard

  state.chatInFlight = true;
  fetchBtn.disabled = true;

  try {
    const data = await callLlm(...);
    renderComparison(data);
  } finally {
    state.chatInFlight = false;
    fetchBtn.disabled = state.selectedMsgIndex === null;  // restore correct state
  }
});
```

**Do not** rely solely on `fetchBtn.disabled = true` as the guard — multiple async code paths may re-enable the button mid-flight (e.g., `selectMessage` enabling it while a fetch is in progress).

---

## Common Mistake: Falsy Check on Nullable Index

State values that represent a selected index are `null` when unset. Do **not** use a falsy check (`!value`) because a legitimate index of `0` is falsy.

#### Wrong
```javascript
if (!state.selectedMsgIndex) return;  // blocks index 0, which may be valid
```

#### Correct
```javascript
if (state.selectedMsgIndex === null) return;
```

In this project, message cursors are 1-indexed (start at 1), so `0` never occurs in practice. However the strict null check is still required for correctness and clarity.

---

## Common Mistake: Shadowing the `window` Global

Do not name a local variable `window`. It shadows the browser's global `window` object and causes subtle breakage (event listeners, `window.location`, etc. may fail silently).

#### Wrong
```javascript
const window = parseInt(retrieveWindowInput.value) || 10;  // shadows browser global!
```

#### Correct
```javascript
const winSize = Math.max(1, Math.min(500, parseInt(retrieveWindowInput.value) || 10));
```

Use a descriptive name (`winSize`, `windowSize`, `retrieveWindow`) instead.

---

## Common Mistake: retrieve_window Passed Without Clamping

User-controlled numeric inputs should be validated and clamped before sending to the API. `parseInt` alone does not guard against `NaN`, `0`, or extreme values.

#### Wrong
```javascript
retrieve_window: parseInt(retrieveWindowInput.value)
```

#### Correct
```javascript
retrieve_window: Math.max(1, Math.min(500, parseInt(retrieveWindowInput.value) || 10))
```
