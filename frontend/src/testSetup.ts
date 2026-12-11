import '@testing-library/jest-dom';

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

globalThis.ResizeObserver = ResizeObserverMock as unknown as typeof ResizeObserver;

const memStore = new Map<string, string>();
const storageMock: Storage = {
  get length() {
    return memStore.size;
  },
  clear: () => memStore.clear(),
  getItem: (k: string) => memStore.get(k) ?? null,
  key: (i: number) => Array.from(memStore.keys())[i] ?? null,
  removeItem: (k: string) => {
    memStore.delete(k);
  },
  setItem: (k: string, v: string) => {
    memStore.set(k, String(v));
  },
};

Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: storageMock });
if (typeof window !== 'undefined') {
  Object.defineProperty(window, 'localStorage', { configurable: true, value: storageMock });
}
