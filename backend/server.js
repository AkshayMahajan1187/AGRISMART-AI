// server.js
import express from 'express';
import cors from 'cors';
import dotenv from 'dotenv';
import userRoutes from './routes/users.js';
import clerkRoutes from './routes/clerk.js';
import productRoutes from './routes/products.js';
import orderRoutes from './routes/orders.js';
import schemeRoutes from './routes/schemes.js';
import storeRoutes from './routes/store.js';
import chatbotRoutes from './routes/chatbot.js';
import cartRoutes from './routes/cart.js';

dotenv.config();

const app = express();

// CORS: only allow the frontend origins listed in CORS_ORIGINS (comma-separated)
const allowedOrigins = (process.env.CORS_ORIGINS || 'http://localhost:5173')
  .split(',')
  .map((o) => o.trim());

app.use(cors({
  origin: allowedOrigins,
  methods: ['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS'],
  allowedHeaders: ['Content-Type', 'Authorization', 'X-Requested-With'],
  credentials: true,
}));

app.use(express.json({ limit: '1mb' }));
app.use(express.urlencoded({ extended: true, limit: '1mb' }));

// Routes
app.use('/api/users', userRoutes);
app.use('/api/clerk', clerkRoutes);
app.use('/api/products', productRoutes);
app.use('/api/orders', orderRoutes);
app.use('/api/schemes', schemeRoutes);
app.use('/api/store', storeRoutes);
app.use('/api/chatbot', chatbotRoutes);
app.use('/api/cart', cartRoutes);

// Health check
app.get('/', (req, res) => {
  res.json({
    success: true,
    message: 'AgriSmart AI API - Supabase Edition',
    status: 'running',
    endpoints: {
      users: '/api/users',
      products: '/api/products',
      orders: '/api/orders',
      chatbot: '/api/chatbot/chat',
      health: '/'
    }
  });
});

// 404 handler
app.use('*', (req, res) => {
  res.status(404).json({ 
    success: false, 
    error: 'Route not found',
    path: req.originalUrl 
  });
});

// Error handler
app.use((err, req, res, next) => {
  console.error('Server Error:', err);
  res.status(500).json({ 
    success: false, 
    error: 'Internal server error'
  });
});

const PORT = process.env.PORT || 5000;
app.listen(PORT, () => {
  console.log(`\n🚀 Server running on port ${PORT}`);
  console.log(`📍 Local: http://localhost:${PORT}`);
  console.log(`🗄️  Database: Supabase PostgreSQL`);
  console.log('');
});