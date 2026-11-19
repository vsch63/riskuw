import '@testing-library/jest-dom'

// Mock window.matchMedia for Ant Design responsiveObserver
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: jest.fn().mockImplementation(query => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: jest.fn(),
    removeListener: jest.fn(),
    addEventListener: jest.fn(),
    removeEventListener: jest.fn(),
    dispatchEvent: jest.fn(),
  })),
})

// Mock getComputedStyle for Ant Design Table scrollbar measurement
Object.defineProperty(window, 'getComputedStyle', {
  writable: true,
  value: jest.fn().mockReturnValue({
    getPropertyValue: () => '',
  }),
})