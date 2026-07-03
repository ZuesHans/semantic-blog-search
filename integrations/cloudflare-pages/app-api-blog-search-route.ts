// Copy this file to the website repo as:
// app/api/blog-search/route.ts
//
// Required Cloudflare Pages environment variables:
// SEARCH_API_URL=https://api.keronshans.top/search
// SEARCH_API_TOKEN=<same token as semantic-blog-search config.yaml>

export const runtime = "edge";

const DEFAULT_TOP_K = 5;
const MAX_TOP_K = 10;
const SEARCH_TIMEOUT_MS = 8000;

export async function GET(request: Request) {
  const searchApiUrl = process.env.SEARCH_API_URL;
  const searchApiToken = process.env.SEARCH_API_TOKEN;

  if (!searchApiUrl || !searchApiToken) {
    return Response.json(
      { error: "Search API is not configured" },
      { status: 500 },
    );
  }

  const { searchParams } = new URL(request.url);
  const query = searchParams.get("q")?.trim();
  const topK = normalizeTopK(searchParams.get("top_k"));

  if (!query) {
    return Response.json({ error: "q is required" }, { status: 400 });
  }

  const upstreamUrl = new URL(searchApiUrl);
  upstreamUrl.searchParams.set("q", query);
  upstreamUrl.searchParams.set("top_k", topK);

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), SEARCH_TIMEOUT_MS);

  try {
    const upstreamResponse = await fetch(upstreamUrl, {
      headers: {
        Authorization: `Bearer ${searchApiToken}`,
      },
      signal: controller.signal,
    });

    const body = await readJson(upstreamResponse);
    if (!upstreamResponse.ok) {
      return Response.json(
        { error: "Search API request failed" },
        { status: upstreamResponse.status },
      );
    }

    return Response.json(body, { status: upstreamResponse.status });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      return Response.json(
        { error: "Search API timed out" },
        { status: 504 },
      );
    }

    return Response.json(
      { error: "Search API request failed" },
      { status: 502 },
    );
  } finally {
    clearTimeout(timeout);
  }
}

function normalizeTopK(value: string | null): string {
  const parsed = Number.parseInt(value || "", 10);
  if (!Number.isFinite(parsed)) {
    return String(DEFAULT_TOP_K);
  }

  return String(Math.min(Math.max(parsed, 1), MAX_TOP_K));
}

async function readJson(response: Response) {
  const contentType = response.headers.get("content-type") || "";
  if (!contentType.toLowerCase().includes("application/json")) {
    throw new Error("Search API returned non-JSON response");
  }

  return response.json();
}
