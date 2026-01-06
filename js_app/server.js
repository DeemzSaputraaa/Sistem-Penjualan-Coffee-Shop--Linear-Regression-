const path = require('path');
const express = require('express');
const { spawn } = require('child_process');

const app = express();
const PORT = process.env.PORT || 3000;

app.use(express.json({ limit: '1mb' }));
app.use(express.static(path.join(__dirname, 'public')));

function runPredict(payload) {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(__dirname, 'scripts', 'predict.py');
    const py = spawn('python', [scriptPath], { cwd: __dirname });

    let out = '';
    let err = '';

    py.stdout.on('data', (d) => { out += d.toString(); });
    py.stderr.on('data', (d) => { err += d.toString(); });

    py.on('close', (code) => {
      if (code !== 0) {
        return reject(new Error(err || `predict.py exited with code ${code}`));
      }
      try {
        resolve(JSON.parse(out));
      } catch (parseErr) {
        reject(parseErr);
      }
    });

    py.stdin.write(JSON.stringify(payload));
    py.stdin.end();
  });
}

app.get('/api/meta', async (req, res) => {
  try {
    const data = await runPredict({ action: 'meta' });
    res.json(data);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/forecast', async (req, res) => {
  const { target_date, horizon } = req.body || {};
  if (!target_date || !horizon) {
    return res.status(400).json({ error: 'target_date and horizon are required.' });
  }
  try {
    const data = await runPredict({ action: 'forecast', target_date, horizon });
    res.json(data);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/top3', async (req, res) => {
  const { hour } = req.body || {};
  if (hour === undefined || hour === null) {
    return res.status(400).json({ error: 'hour is required.' });
  }
  try {
    const data = await runPredict({ action: 'top3', hour });
    res.json(data);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/restock', async (req, res) => {
  const { start_date, end_date, safety_pct } = req.body || {};
  if (!start_date || !end_date || safety_pct === undefined || safety_pct === null) {
    return res.status(400).json({ error: 'start_date, end_date, and safety_pct are required.' });
  }
  try {
    const data = await runPredict({ action: 'restock', start_date, end_date, safety_pct });
    res.json(data);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.listen(PORT, () => {
  console.log(`JS app running on http://localhost:${PORT}`);
});
