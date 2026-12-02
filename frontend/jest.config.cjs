module.exports = {
  testEnvironment: 'jsdom',
  setupFiles: ['<rootDir>/scripts/jest-polyfills.cjs'],
  watchman: false,
  roots: ['<rootDir>/src'],
  setupFilesAfterEnv: ['<rootDir>/src/setupTests.js'],
  transform: { '^.+\\.[jt]sx?$': 'babel-jest' },
  moduleNameMapper: {
    '\\.module\\.css$': 'identity-obj-proxy',
    '\\.(css|less|scss|sass)$': '<rootDir>/scripts/style-mock.cjs',
    '\\.(png|jpg|jpeg|gif|svg|ico)$': '<rootDir>/scripts/file-mock.cjs',
  },
  clearMocks: true,
};
