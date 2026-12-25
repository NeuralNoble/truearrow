export function makeQueue() {
  const items: string[] = [];
  return {
    push(text: string) {
      items.push(text);
    },
    drain(use: (s: { text: string }) => void) {
      for (const text of items) {
        use({ text });
      }
    },
  };
}
