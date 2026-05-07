const express = require('express');
const path = require('path');
const fs = require('fs');
const cors = require('cors');

const app = express();
const PORT = process.env.PORT || 3000;

// Results directory: ../results relative to backend folder
const RESULTS_DIR = path.resolve(__dirname, '../../results');

app.use(cors());
app.use(express.json());

// Health check
app.get('/api/health', (req, res) => {
  res.json({ ok: true, resultsDir: RESULTS_DIR });
});

// List all experiment directories
app.get('/api/experiments', (req, res) => {
  try {
    if (!fs.existsSync(RESULTS_DIR)) {
      return res.status(404).json({ error: 'Results directory not found' });
    }
    const entries = fs.readdirSync(RESULTS_DIR, { withFileTypes: true });
    const experiments = entries
      .filter(e => e.isDirectory())
      .map(e => e.name);
    res.json({ experiments });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// List subdirectories and files of an experiment
app.get('/api/experiments/:name/subdirs', (req, res) => {
  try {
    const expDir = path.join(RESULTS_DIR, req.params.name);
    if (!fs.existsSync(expDir)) {
      return res.status(404).json({ error: 'Experiment not found' });
    }
    const entries = fs.readdirSync(expDir, { withFileTypes: true });
    const subdirs = entries
      .filter(e => e.isDirectory())
      .map(e => {
        const subPath = path.join(expDir, e.name);
        const files = fs.readdirSync(subPath).filter(f => {
          const fpath = path.join(subPath, f);
          return fs.statSync(fpath).isFile();
        });
        return {
          name: e.name,
          files
        };
      });
    res.json({ experiment: req.params.name, subdirs });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Read a specific JSON file inside a subdirectory
app.get('/api/experiments/:name/subdirs/:subdir/files/:file', (req, res) => {
  try {
    const fileName = decodeURIComponent(req.params.file);
    // Prevent directory traversal
    const safeSubdir = path.normalize(req.params.subdir).replace(/^(\.\.\/|\/)/g, '');
    const safeFile = path.normalize(fileName).replace(/^(\.\.\/|\/)/g, '');
    const filePath = path.join(RESULTS_DIR, req.params.name, safeSubdir, safeFile);

    // Ensure it's still inside RESULTS_DIR
    if (!filePath.startsWith(RESULTS_DIR)) {
      return res.status(403).json({ error: 'Invalid path' });
    }
    if (!fs.existsSync(filePath)) {
      return res.status(404).json({ error: 'File not found' });
    }
    const content = fs.readFileSync(filePath, 'utf-8');
    const data = JSON.parse(content);
    res.json(data);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Read summary.csv
app.get('/api/experiments/:name/summary-csv', (req, res) => {
  try {
    const csvPath = path.join(RESULTS_DIR, req.params.name, 'summary.csv');
    if (!fs.existsSync(csvPath)) {
      return res.status(404).json({ error: 'summary.csv not found' });
    }
    const content = fs.readFileSync(csvPath, 'utf-8');
    res.setHeader('Content-Type', 'text/csv');
    res.send(content);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Serve static frontend files if dist exists
const STATIC_DIR = path.resolve(__dirname, '../frontend/dist');
if (fs.existsSync(STATIC_DIR)) {
  app.use(express.static(STATIC_DIR));
  app.get('*', (req, res) => {
    if (req.path.startsWith('/api')) return res.status(404).json({ error: 'API not found' });
    res.sendFile(path.join(STATIC_DIR, 'index.html'));
  });
}

app.listen(PORT, () => {
  console.log(`Dashboard backend listening on http://localhost:${PORT}`);
  console.log(`Results directory: ${RESULTS_DIR}`);
  if (fs.existsSync(STATIC_DIR)) {
    console.log(`Serving frontend from: ${STATIC_DIR}`);
  } else {
    console.log(`Frontend dist not found at: ${STATIC_DIR}`);
  }
});
