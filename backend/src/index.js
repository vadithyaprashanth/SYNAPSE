const express = require('express');
const cors = require('cors');
const helmet = require('helmet');
const config = require('./config');
const { attachUser } = require('./middleware/auth');
const { apiLimiter } = require('./middleware/rateLimit');

const authRoutes = require('./routes/auth');
const chatRoutes = require('./routes/chat');
const conversationRoutes = require('./routes/conversations');
const datasetRoutes = require('./routes/dataset');
const healthRoutes = require('./routes/health');

const app = express();

app.use(helmet());
app.use(
  cors({
    origin: config.CORS_ORIGIN.split(',').map((s) => s.trim()),
    credentials: true,
  })
);
app.use(express.json({ limit: '2mb' }));
app.use('/api', apiLimiter);
app.use('/api', attachUser);

app.use('/api/health', healthRoutes);
app.use('/api/auth', authRoutes);
app.use('/api/chat', chatRoutes);
app.use('/api/conversations', conversationRoutes);
app.use('/api', datasetRoutes);

app.use((err, req, res, next) => {
  const status = err.response?.status || err.status || 500;
  const message = err.response?.data?.detail || err.response?.data?.error || err.message || 'Internal Server Error';
  console.error(`[Express Error] ${req.method} ${req.originalUrl} -> ${status}: ${message}`);
  res.status(status).json({ error: message });
});

app.listen(config.PORT, () => {
  console.log(`MWI Express Backend listening on http://localhost:${config.PORT} (AI Service: ${config.AI_SERVICE_URL})`);
});
