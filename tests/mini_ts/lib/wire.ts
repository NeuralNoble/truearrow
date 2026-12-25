export type Shape = { text: string };

export interface Line {
  write(s: string): void;
  close(): void;
}

class Phone implements Line {
  write(s: string) {
    console.log(s);
  }
  close() {}
}

class Radio implements Pick<Line, "close"> {
  close() {}
}

export function pickLine(loud: boolean): Line {
  return loud ? new Phone() : (new Radio() as unknown as Line);
}

export function transmit(shape: Shape) {
  const line = pickLine(true);
  line.write(shape.text);
  line.close();
}
