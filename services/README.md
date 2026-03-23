# Service files

- Making userlevel systemd file
- Flask logs are saved in `logs/` with `app.log`
- And current log are available in `logs/systemd.log` and stderr at `logs/systemd.err`

# Crontab

- Timing of the jobs are written in `cron_time.conf`
    - Each line represents one  cron time

- Run `./crontab.sh`, it will output commands in crontab format
- Open `crontab -e` to add jobs by copying the output
