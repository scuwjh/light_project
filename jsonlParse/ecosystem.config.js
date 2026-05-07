module.exports = {
  apps: [
    {
      name: 'frontend-preview',
      script: 'npx',
      args: 'vite preview --port 3001',
      cwd: '/data/wangjiahao/wjh_project/jsonlParse/frontend',
      interpreter: 'none',
      env: {
        NODE_ENV: 'production'
      },
      autorestart: false,
      watch: false
    },
    {
      name: 'backend-prod',
      script: '/data/wangjiahao/miniconda3/envs/jsonl_parse_env/bin/uvicorn',
      args: 'app.main:app --host 0.0.0.0 --port 8801 --env-file .env.prod',
      cwd: '/data/wangjiahao/wjh_project/jsonlParse/backend',
      interpreter: 'none',
      autorestart: false,
      watch: false
    }
  ]
};
