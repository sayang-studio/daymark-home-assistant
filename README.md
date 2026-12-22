# Daymark for Home Assistant

Your [Daymark](https://daymark.fobr.dk) decks in Home Assistant: when the next moment is, how many
days are left, a calendar and a picture. It works with daymark.fobr.dk and with a Daymark of your
own, and only reads.

## What you get

Each deck you are a member of becomes a device with five entities (here for a deck called Lisbon):

| Entity                      | What it says                                                                    |
| --------------------------- | ------------------------------------------------------------------------------- |
| `sensor.lisbon_next_moment` | When the next moment is, as a timestamp                                         |
| `sensor.lisbon_days_left`   | Calendar days until its day; attribute `words`, such as “In 12 days”            |
| `sensor.lisbon_next_title`  | Its headline; attributes `eyebrow`, `local_date_time`, `time_zone`, `url`, more |
| `calendar.lisbon_moments`   | Every moment, repeating ones too; a moment at midnight is a whole day           |
| `image.lisbon_next_picture` | The next moment as a greyscale picture, 800 × 480                               |

With nothing to come, the sensors are unknown. A surprise is called “A surprise” until it is
revealed, and is in the calendar only after that. Hidden moments and archived decks stay out, and so
do past moments in a deck that hides them.

Daymark is asked every 15 minutes (or as often as **Configure** says), and also just after a
moment and after midnight. A request that gets no answer is asked again after 10 seconds; only
when that fails too do the entities become unavailable, and the next try comes 2 minutes later.

## Install

You need Home Assistant 2026.10 or later.

1. From Home Assistant 2026.11, open **Settings → Marketplace → Add from link** and enter
   `https://github.com/sayang-studio/daymark-home-assistant`; then find **Daymark** there and choose
   **Install**. In 2026.10, do it in HACS: **⋮ → Custom repositories**, type **Integration**, then
   download it and restart Home Assistant. Or copy `custom_components/daymark` into your
   `config/custom_components` and restart.
2. In Daymark, open **Your account → Access tokens** and make a **read-only** token. Copy it: it is
   shown once.
3. In Home Assistant choose **Settings → Devices & services → Add integration → Daymark** and enter
   the server's address and the token.

Plain `http://` is accepted only for addresses on your own network. Daymark is asked every 15
minutes, and right after a moment comes and after midnight; **Configure** on the integration changes
the minutes. When the token runs out, Home Assistant asks
for a new one.

## Examples

Say it in the morning, the last week before:

```yaml
automation:
  - alias: Days until Lisbon
    triggers:
      - trigger: time
        at: '07:30:00'
    conditions:
      - condition: numeric_state
        entity_id: sensor.lisbon_days_left
        above: 0
        below: 8
    actions:
      - action: notify.notify
        data:
          message: >
            {{ states('sensor.lisbon_next_title') }}:
            {{ state_attr('sensor.lisbon_days_left', 'words') }}
```

Turn the lights on when the moment comes. No webhook is needed, as the sensor is a timestamp:

```yaml
automation:
  - alias: The moment is here
    triggers:
      - trigger: time
        at: sensor.lisbon_next_moment
    actions:
      - action: light.turn_on
        target:
          entity_id: light.living_room
        data:
          effect: colorloop
```

A day before any moment in the deck:

```yaml
automation:
  - alias: Tomorrow
    triggers:
      - trigger: calendar
        entity_id: calendar.lisbon_moments
        event: start
        offset: '-24:00:00'
    actions:
      - action: notify.notify
        data:
          message: 'Tomorrow: {{ trigger.calendar_event.summary }}'
```

On a dashboard:

```yaml
type: picture-entity
entity: image.lisbon_next_picture
show_state: false
show_name: false
```

The sensors follow the next moment only; the calendar has them all. For the whole deck as Daymark
shows it, with its photographs and a countdown for every moment, open the deck's kiosk link,
`/d/<deck>?kiosk` (Share and access → On a TV or a wall), in the browser of the tablet or TV
itself. It can't go in a Webpage card: Daymark lets other sites frame only its embedded
countdowns. One of those, for a moment of a deck shared by link, does fit in a card (the address
is in the share dialog: choose the moment, then Share as → Embed on a website):

```yaml
type: iframe
url: https://daymark.example.com/e/lisbon/<moment id>?size=square
aspect_ratio: 100%
```

## Privacy

Home Assistant sends the token to the address you entered and nowhere else, and follows no
redirects. Diagnostics leave out the token, the address and everyone's words.

## Working on it

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-test.txt
.venv/bin/pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

The tests answer from `tests/fixtures`, recorded from a Daymark with made-up decks. The times of
repeating moments follow Daymark's `packages/core`; change both together.
