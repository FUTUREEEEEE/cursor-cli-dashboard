#!/usr/bin/env bash
SESSION="cursor-dashboard"
DIR="$(cd "$(dirname "$0")/.." && pwd)"

case "${1:-start}" in
  start)
    if tmux has-session -t "$SESSION" 2>/dev/null; then
      echo "Session $SESSION already running. Attach: tmux attach -t $SESSION"
      exit 0
    fi
    tmux new-session -d -s "$SESSION" -c "$DIR" \
      "export PYTHONPATH=$DIR/src; exec $DIR/scripts/run-server.sh"
    echo "Started in tmux session: $SESSION"
    echo "内网: http://$(hostname -I | awk '{print $1}'):${DASHBOARD_PORT:-8765}"
    echo "Attach: tmux attach -t $SESSION"
    ;;
  stop)
    tmux kill-session -t "$SESSION" 2>/dev/null && echo "Stopped $SESSION" || echo "Not running"
    ;;
  restart)
    "$0" stop
    sleep 1
    "$0" start
    ;;
  status)
    if tmux has-session -t "$SESSION" 2>/dev/null; then
      echo "running"
      tmux list-panes -t "$SESSION" -F '#{pane_current_command}' 2>/dev/null
    else
      echo "stopped"
    fi
    ;;
  attach)
    tmux attach -t "$SESSION"
    ;;
  *)
    echo "Usage: $0 {start|stop|restart|status|attach}"
    exit 1
    ;;
esac
