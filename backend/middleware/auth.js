import { clerkClient } from '@clerk/clerk-sdk-node';

// Verifies the Clerk session token and sets req.auth.userId.
export const requireAuth = async (req, res, next) => {
  try {
    const authHeader = req.headers.authorization;
    if (!authHeader || !authHeader.startsWith('Bearer ')) {
      return res.status(401).json({ error: 'No token provided' });
    }
    const token = authHeader.split(' ')[1];
    const verified = await clerkClient.verifyToken(token);
    req.auth = { userId: verified.sub };
    next();
  } catch (error) {
    console.error('Auth error:', error.message);
    res.status(401).json({ error: 'Invalid or expired token' });
  }
};

// Allows only users listed in ADMIN_USER_IDS (comma-separated Clerk user IDs).
// Use after requireAuth.
export const requireAdmin = (req, res, next) => {
  const admins = (process.env.ADMIN_USER_IDS || '')
    .split(',')
    .map((id) => id.trim())
    .filter(Boolean);

  if (!req.auth || !admins.includes(req.auth.userId)) {
    return res.status(403).json({ error: 'Admin access required' });
  }
  next();
};
