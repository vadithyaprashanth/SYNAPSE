const express = require('express');
const { z } = require('zod');
const { signUserToken } = require('../middleware/auth');
const { validateBody } = require('../middleware/validate');

const router = express.Router();

const ENTERPRISE_PROFILES = [
  {
    id: 'analyst-default',
    name: 'MWI Investigator',
    email: 'investigator@mwi.in',
    role: 'Enterprise Intelligence Analyst',
    department: 'Trust & Safety / Ops',
  },
  {
    id: 'emp-002',
    name: 'Meera Krishnan',
    email: 'meera.krishnan@mwi.in',
    role: 'VP of Engineering',
    department: 'Engineering',
  },
  {
    id: 'emp-040',
    name: 'Priya Sharma',
    email: 'priya.sharma@mwi.in',
    role: 'Finance Operations Lead',
    department: 'Finance',
  },
];

const loginSchema = z.object({
  email: z.string().email().optional(),
  name: z.string().min(1).max(100).optional(),
  role: z.string().min(1).max(100).optional(),
  profileId: z.string().optional(),
});

router.post('/login', validateBody(loginSchema), (req, res) => {
  const { email, name, role, profileId } = req.validatedBody;
  let user = ENTERPRISE_PROFILES.find((p) => p.id === profileId || p.email === email);
  if (!user) {
    user = {
      id: email ? `user-${email.split('@')[0]}` : 'analyst-custom',
      name: name || (email ? email.split('@')[0] : 'MWI Analyst'),
      email: email || 'analyst@mwi.in',
      role: role || 'Enterprise Analyst',
      department: 'MWI Enterprise',
    };
  }
  const token = signUserToken(user);
  res.json({ token, user });
});

router.get('/me', (req, res) => {
  res.json({ user: req.user, profiles: ENTERPRISE_PROFILES });
});

module.exports = router;
