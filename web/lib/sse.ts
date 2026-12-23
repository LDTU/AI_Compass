/** Đọc SSE từ `fetch` (cần POST nên không dùng được EventSource). */
export type SseEvent = { event: string; data: unknown };

export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      // Giữ lại "\r" cuối: có thể là nửa đầu của "\r\n" bị cắt giữa hai gói
      const usable = !done && buffer.endsWith("\r") ? buffer.length - 1 : buffer.length;
      const blocks = buffer.slice(0, usable).replace(/\r\n?/g, "\n").split("\n\n");
      buffer = (blocks.pop() ?? "") + buffer.slice(usable);
      for (const block of blocks) {
        const event = parse(block);
        if (event) yield event;
      }
      if (done) return;
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}

function parse(block: string): SseEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  return data.length ? { event, data: JSON.parse(data.join("\n")) } : null;
}
