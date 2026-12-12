import React from 'react';
import { Link } from 'react-router-dom';

const NotFound = () => (
  <div className="page-fallback">
    <h2>Page not found</h2>
    <p>The page you are looking for does not exist.</p>
    <Link to="/">Go to Home</Link>
  </div>
);

export default NotFound;
