async function postJSON(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

async function moderate(action) {
  const result = document.getElementById("mod-result");
  const user_id = document.getElementById("mod-user").value.trim();
  const reason = document.getElementById("mod-reason").value.trim() || "Dashboard moderation";
  const minutes = Number(document.getElementById("mod-minutes").value || 10);
  if (!user_id) { result.textContent = "Enter a Discord User ID first."; return; }
  if (!confirm(`Confirm ${action} for Discord user ${user_id}?`)) return;
  result.textContent = "Processing...";
  try {
    const data = await postJSON(`/api/moderation/${action}`, {user_id, reason, minutes});
    result.textContent = data.message || "Action completed.";
    result.className = "result success";
  } catch (error) {
    result.textContent = error.message;
    result.className = "result failure";
  }
}

async function createChannel() {
  const result = document.getElementById("channel-result");
  const name = document.getElementById("channel-name").value.trim();
  const type = document.getElementById("channel-type").value;
  if (!name) { result.textContent = "Enter a channel name."; return; }
  result.textContent = "Creating channel...";
  try {
    const data = await postJSON("/api/channels", {name, type});
    result.textContent = `Created #${data.channel.name}`;
    result.className = "result success";
    setTimeout(() => location.reload(), 1200);
  } catch (error) {
    result.textContent = error.message;
    result.className = "result failure";
  }
}
