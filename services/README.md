# systemd service for a Flask app

- Turn **Flask** application (`app.py`) into a **systemd user service**.
- Run the script from the base directory and it will:
    - Create a user systemd service file (`~/.config/systemd/user/flask-app.service`).
    ```bash
    ./services/create_flask_service.sh
    ```

- After the script finishes you can manage the service with the usual `systemctl --user` commands:

```bash
# Check status
systemctl --user status flask-app.service

# Stop / restart
systemctl --user stop  flask-app.service
systemctl --user start flask-app.service
systemctl --user restart flask-app.service
```

## View live logs

- flask log:
    ```bash
    tail -f logs/app.log
    ```

- systemd logs:
```
tail -f logs/systemd.log
tail -f logs/systemd.err # these contains flask logs as well
```

# Crontab

- Timing of the jobs are written in `cron_time.conf`
    - Each line represents one  cron time

- Run `./crontab.sh`, it will output commands in crontab format
- Open `crontab -e` to add jobs by copying the output
