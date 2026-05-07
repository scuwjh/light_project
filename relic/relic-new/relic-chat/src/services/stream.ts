import type { SendMessageRequest, StreamChunk } from '@/types';

const API_BASE_URL = '/api'; // 使用 Vite 代理

export interface StreamCallbacks {
  onContent: (chunk: StreamChunk) => void;
  onInvite: (chunk: StreamChunk) => void;
  onSwitch: (chunk: StreamChunk) => void;
  onDone: () => void;
  onError: (error: Error) => void;
}

export class StreamController {
  private abortController: AbortController | null = null;

  async sendMessage(
    request: SendMessageRequest,
    callbacks: StreamCallbacks
  ): Promise<void> {
    this.abortController = new AbortController();

    try {
      const response = await fetch(`${API_BASE_URL}/chat/send`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(request),
        signal: this.abortController.signal,
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const reader = response.body?.getReader();
      if (!reader) {
        throw new Error('No response body');
      }

      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6);
            if (data === '[DONE]') {
              callbacks.onDone();
              return;
            }

            try {
              const chunk: StreamChunk = JSON.parse(data);
              switch (chunk.type) {
                case 'content':
                  callbacks.onContent(chunk);
                  break;
                case 'invite':
                  callbacks.onInvite(chunk);
                  break;
                case 'switch':
                  callbacks.onSwitch(chunk);
                  break;
                case 'done':
                  callbacks.onDone();
                  return;
              }
            } catch (e) {
              console.error('Failed to parse chunk:', e);
            }
          }
        }
      }
    } catch (error) {
      if ((error as Error).name === 'AbortError') {
        return;
      }
      callbacks.onError(error as Error);
    }
  }

  abort(): void {
    this.abortController?.abort();
    this.abortController = null;
  }
}

export const streamController = new StreamController();
