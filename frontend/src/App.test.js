import { API_BASE_URL, apiUrl } from './config';

test('API base URL defaults to the local Django server', () => {
  expect(API_BASE_URL).toBe('http://localhost:8000');
});

test('apiUrl joins paths with exactly one slash', () => {
  expect(apiUrl('/api/health/')).toBe('http://localhost:8000/api/health/');
  expect(apiUrl('api/health/')).toBe('http://localhost:8000/api/health/');
});
