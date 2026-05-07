PID=$1
NOTIFY_SCRIPT=$2

echo "监控进程id：$PID"
while kill -0 "$PID" 2>/dev/null; do
    sleep 30
done
echo "进程已结束，发送通知"

bash "$NOTIFY_SCRIPT"
