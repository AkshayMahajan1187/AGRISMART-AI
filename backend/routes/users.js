import express from 'express';
import supabase from '../config/supabase.js';
import { requireAuth } from '../middleware/auth.js';

const router = express.Router();

// Get the signed-in user's own profile. Users can only read their own record.
router.get('/:clerkId', requireAuth, async (req, res) => {
  if (req.params.clerkId !== req.auth.userId) {
    return res.status(403).json({ error: 'Not authorized' });
  }

  const { data, error } = await supabase
    .from('users')
    .select('*')
    .eq('clerk_id', req.auth.userId)
    .maybeSingle();

  if (error) return res.status(400).json({ error: error.message });
  if (!data) return res.status(404).json({ error: 'User not found' });

  res.json({ success: true, data });
});

export default router;
