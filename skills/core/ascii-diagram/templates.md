# Diagram Templates

Copy a template and adapt it. Every example was built on a character grid and
fits in 78 columns or fewer. Unicode examples are for terminal replies and
Markdown; examples marked ASCII are pure 0x20–0x7E for source comments and
other non-UTF-8 targets. Format rules live in `SKILL.md`.

## `flow` — pick the form

Use when the reader picks a form by the relation that matters. The question is
in the root box; each leaf names a form and its template.

```
                      ┌───────────────────────┐
                      │ What is the relation? │
                      └───────────┬───────────┘
                                  │
       ┌─────────────────┬────────┴────────┬─────────────────┐
       ▼                 ▼                 ▼                 ▼
┌─────────────┐   ┌─────────────┐   ┌─────────────┐   ┌─────────────┐
│  hierarchy  │   │    flow     │   │    time     │   │   amount    │
│    tree     │   │   arrows    │   │  waveform   │   │  bar chart  │
└─────────────┘   └─────────────┘   └─────────────┘   └─────────────┘
```

## `block` — components and links

Use for components and the buses or signals connecting them. Put the link name
and speed on the arrow; direction comes from the arrowheads.

```
            ┌─────────────┐                   ┌───────────┐
            │             │◀── I2C 400 kHz ──▶│  BMP280   │
            │             │                   └───────────┘
            │  STM32F407  │
            │   168 MHz   │
            │             │                   ┌───────────┐
            │             │◀── SPI 10 MHz ───▶│  W25Q32   │
            └─────────────┘                   └───────────┘
                   │ UART 115200
                   ▼
            ┌─────────────┐
            │   host PC   │
            └─────────────┘
```

## `tree` — hierarchy

Use for hierarchy: files, call trees, ownership. Notes line up in one column
right of the names.

```
src/
├── main.c          entry; init + scheduler start
├── drivers/
│   ├── i2c.c       polled I2C master
│   └── spi.c       DMA SPI, 10 MHz
├── app/
│   ├── sensor.c    read BMP280 every 100 ms
│   └── logger.c    ring buffer → UART
└── boot/
    └── startup.s   vector table, .data copy
```

## `sequence` — messages over time

Use for messages between participants. Time runs downward; each lifeline is one
vertical line; arrowheads show direction.

```
   Master                          Slave 0x50
      │                                 │
      │── START ───────────────────────▶│
      │── 0x50 (addr + W) ─────────────▶│
      │◀───────────────────────── ACK ──│
      │── 0x3B (data) ─────────────────▶│
      │◀───────────────────────── ACK ──│
      │── STOP ────────────────────────▶│
      │                                 │
```

## `timing` — waveform

Use for signal levels and edges over time. One cell per bit; `▼` marks the
event; bit names sit over their cells.

```
       START                                                      STOP
         ▼                                                         ▼
             A6    A5    A4    A3    A2    A1    A0   R/W   ACK
SCL  ‾‾‾‾‾┐_└‾‾┐__└‾‾┐__└‾‾┐__└‾‾┐__└‾‾┐__└‾‾┐__└‾‾┐__└‾‾┐__└‾‾┐_└‾‾‾‾‾‾‾
SDA  ‾‾‾‾┐_‾‾‾‾‾┐_____└‾‾‾‾‾┐______________________________________└‾‾‾‾‾
```

## `fsm-simple` — state machine cycle

Use for a small cycle of states. `●` marks the initial state; each arrow
label is the trigger or guard.

```
      ┌─────────────┐                    ┌─────────────┐
      │             │── press ──────────▶│             │
●────▶│     UP      │                    │  PRESS_DB   │
      │             │◀── release ────────│             │
      └─────────────┘                    └─────────────┘
             ▲                                  │
             │ stable T                         │ stable T
             │                                  ▼
      ┌─────────────┐                    ┌─────────────┐
      │             │── press ──────────▶│             │
      │ RELEASE_DB  │                    │    DOWN     │
      │             │◀── release ────────│             │
      └─────────────┘                    └─────────────┘
```

## `fsm-complex` — state machine with error hub

Use for error paths and loops. Collect failures in one ERROR hub, give the
return its own labelled path, and label the self-loop once.

```
    ┌───────────┐             ┌───────────┐             ┌───────────┐
●──▶│   IDLE    │── 0xAA ────▶│  HEADER   │── any ─────▶│  LENGTH   │
    └───────────┘             └───────────┘             └───────────┘
          ▲   ▲                                           │   │
          │   └───────┐                                   │   │
          │           │                                   │   │ len ≤ MAX
          │ notify    │       ┌───────────┐               │   │
          │           └─reset─│   ERROR   │◀─ len > MAX ──┘   │
          │                   └───────────┘                   │
          │                         ▲                         │   ┌──byte─┐
          │                         │ crc bad                 ▼   ▼       │
    ┌───────────┐             ┌───────────┐             ┌───────────┐     │
    │ COMPLETE  │◀ crc ok ────│ CHECKSUM  │◀ len bytes ─│  PAYLOAD  │─────┘
    └───────────┘             └───────────┘             └───────────┘
```

## `bitmap` — register bit map

Use for a register. Bit ranges sit over the boxes, field names inside, the
meaning and encodings below as bullets, and a decode example at the end.

```
   15     14     13     12      11:10        9:8          7:4        3:0
┌──────┬──────┬──────┬──────┬───────────┬────────────┬────────────┬────────┐
│ RXEN │ TXEN │ RXIE │ TXIE │ PAR[1:0]  │ STOP[1:0]  │  DIV[3:0]  │  RSVD  │
└──────┴──────┴──────┴──────┴───────────┴────────────┴────────────┴────────┘
```

- `RXEN`, `TXEN`, `RXIE`, `TXIE` — enables; `PAR` 00 none, 01 even, 10 odd;
  `STOP` 00 1, 01 0.5, 10 2, 11 1.5 bits; `DIV` = divider minus one.
- Decode: `0xD850` → RXEN=1, TXEN=1, RXIE=0, TXIE=1, PAR=odd, STOP=1, DIV=÷6.

ASCII version, for a header comment:

```c
/* UART_CR (16-bit, illustrative)
 *   15     14     13     12      11:10        9:8          7:4        3:0
 * +------+------+------+------+-----------+------------+------------+--------+
 * | RXEN | TXEN | RXIE | TXIE | PAR[1:0]  | STOP[1:0]  |  DIV[3:0]  |  RSVD  |
 * +------+------+------+------+-----------+------------+------------+--------+
 */
```

## `memory` — flash and RAM map

Use for address-space layout. Addresses sit at the true boundaries on the left,
labels on the right; state region sizes inside the boxes.

```
0x0801_0000 ┌────────────────────────────┐  FLASH  64 KB
            │ .data  (LMA image)   16 KB │
0x0800_C000 ├────────────────────────────┤
            │ .text  .rodata       32 KB │
0x0800_4000 ├────────────────────────────┤
            │ .isr_vector          16 KB │
0x0800_0000 └────────────────────────────┘

0x2000_5000 ┌────────────────────────────┐  RAM  20 KB used
            │ stack  ↓                SP │
            │             ⋮              │
            │ heap   ↑                   │
0x2000_2000 ├────────────────────────────┤
            │ .bss                  6 KB │
0x2000_0800 ├────────────────────────────┤
            │ .data  (VMA copy)     2 KB │
0x2000_0000 └────────────────────────────┘
```

## `stack-heap` — stack and heap growth

Use to show both growing into one free gap. Stack starts at RAM top and grows
down; heap starts at end of `.bss` and grows up. Note the gap size and say what
happens when the arrows meet.

```
0x2002_0000 ┌──────────────────────────────┐  RAM top  (initial SP)
            │ stack  ↓ grows down          │
            │ main + uart_send frames      │
0x2001_FF80 ├──────────────────────────────┤  ← SP
            │                              │
            │ free gap  ≈ 108 KB           │
            │                              │
0x2000_5000 ├──────────────────────────────┤  heap break (brk)
            │ heap  ↑ grows up             │
            │ malloc blocks                │
0x2000_4000 ├──────────────────────────────┤  end of .bss
            │ .data  .bss                  │
0x2000_0000 └──────────────────────────────┘  RAM base
```

## `stack-frame` — call stack frames

Use for a call-stack view. Each cell is one saved item with exact boundary
addresses; the right column names the item's role.

```
0x2001_0000 ┌──────────────────────────────┐
            │ main: buf[64]          256 B │  locals
0x2000_FF00 ├──────────────────────────────┤
            │ main: saved LR           4 B │  return to startup
0x2000_FEFC ├──────────────────────────────┤
            │ uart_send: arg port      4 B │  argument
0x2000_FEF8 ├──────────────────────────────┤
            │ uart_send: ret address   4 B │  return to main
0x2000_FEF4 ├──────────────────────────────┤
            │ uart_send: saved R4-R7  16 B │  callee-saved
0x2000_FEE4 ├──────────────────────────────┤
            │ uart_send: crc           4 B │  local
0x2000_FEE0 └──────────────────────────────┘  ← SP
```

## `packet` — packet or frame layout

Use for a byte frame. ASCII only, for source comments and protocol headers.
Byte numbers are over the fields; field names and meanings inside.

```
   0     1     2     3           4..13           14    15
+-----+-----+-----+-----+----------------------+-----+-----+
| SOF | LEN | SEQ |TYPE |       PAYLOAD        | CRC | CRC |
|0x5A |1..10| seq |0..3 |      LEN bytes       | hi  | lo  |
+-----+-----+-----+-----+----------------------+-----+-----+
```

## `timeline` — task timeline

Use for scheduled work over time. One row per task; `#` running, `.` waiting;
state the time per character.

```
  ms    0   1   2   3   4   5   6   7   8   9
        |   |   |   |   |   |   |   |   |   |
  adc   ##......##......##......##......##......
  dsp   ..##......##......##......##......##....
  radio ....###.............###.............###.
```

## `matrix` — two-axis assignment

Use for pin-mux or slot assignment. `.` means unavailable; two entries in one
row show the pin conflict.

```
  pin   USART2  USART1  SPI1  I2C1  TIM3
  --------------------------------------
  PA2   TX      .       .     .     .
  PA3   RX      .       .     .     .
  PA5   .       .       SCK   .     .
  PA6   .       .       MISO  .     CH1
  PA7   .       .       MOSI  .     CH2
  PA9   .       TX      .     .     .
  PA10  .       RX      .     .     .
  PB6   .       .       .     SCL   .
  PB7   .       .       .     SDA   .
```

## `chart` — horizontal bars

Use for magnitudes. ASCII bars, ticks over the bars, values right-aligned, and
the unit on the scale row. State the unit per character.

```
        0   15   30   45   60   75   mA
        │    │    │    │    │    │
sleep   ████                         12
idle    ██████████████               42
rx      ███████████████████          57
tx      ██████████████████████████   78
```

## `stacked-bar` — budget split

Use for a budget or split. Cell widths are proportional; label each segment
inside, then put the true boundary totals below. ASCII only.

```
 flash 64 KB   (1 char = 1 KB)
+------+------------+--------+------------------+--------------------+
| boot |  drivers   | proto  |       app        |        free        |
+------+------------+--------+------------------+--------------------+
0      6            18       26                 44                   64 KB
```

## `line-plot` — trend over time

Use for a time series. ASCII only. `*` marks each sample, `|` fills steep
columns, the x axis has ticks every second, and the unit sits on the axis.

```
 100 |
     |
     |
     |                   *************
     |                  *             *
  75 |                 *               *
     |                *                 *
     |               *                   |
     |              *                    *
     |             *                      *
  50 |            *                        *
     |           *                          *
     |          *                            *
     |         *                              |
     |        *                               *
  25 |       *                                 *
     |      *                                   *
     |     *                                     *******
     | ****
     |
   0 + --------+-------+-------+-------+-------+-------+
       0       1       2       3       4       5       6 s
```

## `table` — dense comparison

Use when columns matter more than drawing. Keep prose outside the table.

```
┌──────┬──────┬───────────┬─────────────────┐
│ Bus  │ Pins │ Max rate  │ Typical use     │
├──────┼──────┼───────────┼─────────────────┤
│ I2C  │ 2    │ 400 kHz   │ sensors, EEPROM │
│ SPI  │ 4    │ 10 MHz    │ flash, display  │
│ UART │ 2    │ 115.2 kBd │ logs, host link │
└──────┴──────┴───────────┴─────────────────┘
```

## `good-bad` — before and after

Use in a review or note to show a fix. The bad one has ragged edges, an
unlabelled arrow, and its meaning in prose; the good one shares one grid and
puts the label on the link.

Bad:

```
+------+      +--------+
|  MCU | ---> | BMP280 |
+-----+       +--------+
  reads sensor over i2c
```

Good:

```
┌──────────┐                   ┌──────────┐
│  STM32   │◀── I2C 400 kHz ──▶│  BMP280  │
└──────────┘                   └──────────┘
```
