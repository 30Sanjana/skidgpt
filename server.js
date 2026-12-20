const http = require("http");
const fs = require("fs");
const path = require("path");
const https = require("https");

const root = __dirname;
const envPath = path.join(root, ".env");

function loadEnv() {
  if (!fs.existsSync(envPath)) return;
  for (const rawLine of fs.readFileSync(envPath, "utf8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const separator = line.indexOf("=");
    const key = line.slice(0, separator).trim();
    const value = line.slice(separator + 1).trim().replace(/^["']|["']$/g, "");
    if (key && process.env[key] === undefined) process.env[key] = value;
  }
}

loadEnv();

const port = 8002;
const host = "127.0.0.1";
const apiKey = (process.env.OPENROUTER_API_KEY || "").trim();
const model = (process.env.OPENROUTER_MODEL || "openai/gpt-4o-mini").trim();

function sendJson(response, status, body) {
  const payload = JSON.stringify(body);
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": Buffer.byteLength(payload),
  });
  response.end(payload);
}

function readJson(request) {
  return new Promise((resolve, reject) => {
    let body = "";
    request.on("data", chunk => {
      body += chunk;
      if (body.length > 64 * 1024) {
        reject(new Error("Request is too large"));
        request.destroy();
      }
    });
    request.on("end", () => {
      try {
        resolve(JSON.parse(body));
      } catch {
        reject(new Error("Invalid JSON"));
      }
    });
  });
}

function openRouterReply(messages) {
  return new Promise((resolve, reject) => {
    const payload = JSON.stringify({
      model,
      messages: [
        {
          role: "system",
          content: "You are SkidGPT, a helpful and concise assistant. Answer accurately, admit uncertainty, and keep the user's current goal in mind.",
        },
        ...messages,
      ],
    });
    const request = https.request(
      "https://openrouter.ai/api/v1/chat/completions",
      {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${apiKey}`,
          "Content-Type": "application/json",
          "Content-Length": Buffer.byteLength(payload),
          "X-Title": "SkidGPT",
        },
      },
      upstream => {
        let responseBody = "";
        upstream.on("data", chunk => { responseBody += chunk; });
        upstream.on("end", () => {
          try {
            const data = JSON.parse(responseBody);
            if (upstream.statusCode && upstream.statusCode >= 400) {
              reject(new Error(data.error?.message || `OpenRouter returned status ${upstream.statusCode}`));
              return;
            }
            const reply = data.choices?.[0]?.message?.content?.trim();
            if (!reply) reject(new Error("OpenRouter returned an unexpected response"));
            else resolve(reply);
          } catch (error) {
            reject(error);
          }
        });
      }
    );
    request.setTimeout(60000, () => {
      request.destroy(new Error("OpenRouter request timed out"));
    });
    request.on("error", reject);
    request.end(payload);
  });
}

const server = http.createServer(async (request, response) => {
  if (request.method === "GET" && request.url === "/api/status") {
    sendJson(response, 200, { provider: "openrouter", configured: Boolean(apiKey), model });
    return;
  }

  if (request.method === "POST" && request.url === "/api/chat") {
    try {
      const body = await readJson(request);
      if (!Array.isArray(body.messages) || !body.messages.length) {
        sendJson(response, 400, { error: "Please send a valid text message." });
        return;
      }
      const messages = body.messages
        .slice(-20)
        .filter(item => item && ["user", "assistant"].includes(item.role) && typeof item.content === "string")
        .map(item => ({ role: item.role, content: item.content.trim().slice(0, 4000) }))
        .filter(item => item.content);
      if (!messages.length || messages[messages.length - 1].role !== "user") {
        sendJson(response, 400, { error: "Please send a valid text message." });
        return;
      }
      if (!apiKey) {
        sendJson(response, 503, { error: "OpenRouter API key is not configured." });
        return;
      }
      const reply = await openRouterReply(messages);
      sendJson(response, 200, { reply });
    } catch (error) {
      console.error(error.message);
      sendJson(response, 502, { error: error.message || "The chat provider is unavailable." });
    }
    return;
  }

  if ((request.method === "GET" || request.method === "HEAD") && (request.url === "/" || request.url === "/index.html")) {
    fs.readFile(path.join(root, "index.html"), (error, page) => {
      if (error) {
        response.writeHead(500, { "Content-Type": "text/plain; charset=utf-8" });
        response.end("Could not load index.html");
        return;
      }
      response.writeHead(200, {
        "Content-Type": "text/html; charset=utf-8",
        "Content-Length": page.length,
        "Cache-Control": "no-cache",
      });
      response.end(request.method === "HEAD" ? undefined : page);
    });
    return;
  }

  response.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
  response.end("Not found");
});

server.listen(port, host, () => {
  console.log(`SkidGPT is running at http://${host}:${port}`);
});
