const jwt = require('jsonwebtoken');
const config = require('../config');

const DEFAULT_USER = {
  id: 'analyst-default',
  name: 'MWI Investigator',
  email: 'investigator@mwi.in',
  role: 'Enterprise Intelligence Analyst',
  department: 'Trust & Safety / Ops',
};

function attachUser(req, res, next) {
  const authHeader = req.headers.authorization;
  if (!authHeader) {
    req.user = DEFAULT_USER;
    return next();
  }
  const [scheme, token] = authHeader.split(' ');
  if (scheme !== 'Bearer' || !token) {
    return res.status(401).json({ error: 'Invalid Authorization header format. Expected Bearer token.' });
  }
  try {
    const decoded = jwt.verify(token, config.JWT_SECRET);
    req.user = decoded;
    return next();
  } catch (err) {
    return res.status(401).json({ error: 'Invalid or expired JWT token.' });
  }
}

function signUserToken(payload) {
  return jwt.sign(payload, config.JWT_SECRET, { expiresIn: '7d' });
}

module.exports = { attachUser, signUserToken, DEFAULT_USER };
