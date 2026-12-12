// Central place for the backend URL.
// Override at build/start time with: REACT_APP_API_BASE_URL=http://my-server:8000 npm start
export const API_BASE_URL = (process.env.REACT_APP_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');

export const apiUrl = (path) => `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;
