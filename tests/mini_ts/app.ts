import { send as deliver, type Shape } from "./lib/index.js";
import { makeQueue } from "./lib/queue.js";

const lazy = once(() => import("./lib/late.js"));

function once<T>(make: () => T): () => T {
  let got: T | undefined;
  return () => (got ??= make());
}

export async function handle(text: string) {
  const queue = makeQueue();
  const { drain } = queue;
  queue.push(text);
  drain(answer);
  const { late } = await lazy();
  late(text);
  const seen = new Set<string>();
  seen.add(text);
}

function answer(shape: Shape) {
  deliver(shape);
}

export const run = { start: () => handle("hi") };

export function onlyTypes(x: ReturnType<typeof handle>) {
  return x;
}
