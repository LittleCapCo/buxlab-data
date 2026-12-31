// Reads one day of IEX TOPS 1.6 (pcapng) from stdin and writes each listed
// symbol's regular-session open, high, low, close and volume on IEX.
// usage: iex symbols.txt < file.pcap > out.json
//
// Data provided for free by IEX. By accessing or using IEX Historical Data,
// you agree to the IEX Historical Data Terms of Use
// (https://www.iex.io/legal/hist-data-terms).
package main

import (
	"bufio"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"os"
	"strings"
)

const (
	extendedHours = 0x40 // trade outside the regular session
	oddLot        = 0x20 // fewer than 100 shares: counts for volume, not for prices
)

type trade struct {
	id    uint64
	price int64
	size  uint32
	flags byte
}

var (
	book   = map[string][]trade{} // regular-session trades of the symbols we follow
	events []byte                 // IEX system events, in order
	count  struct{ packets, messages, trades, breaks int64 }
)

// message handles one TOPS message: a system event (S), a trade report (T)
// or a trade break (B), which takes back an earlier trade.
func message(m []byte) {
	count.messages++
	if len(m) >= 10 && m[0] == 'S' {
		if len(events) < 64 {
			events = append(events, m[1])
		}
		return
	}
	if len(m) < 38 || m[0] != 'T' && m[0] != 'B' {
		return
	}
	s := strings.TrimRight(string(m[10:18]), " ")
	list, ok := book[s]
	if !ok {
		return
	}
	id := binary.LittleEndian.Uint64(m[30:38])
	if m[0] == 'B' {
		count.breaks++
		for i := range list {
			if list[i].id == id {
				book[s] = append(list[:i], list[i+1:]...)
				break
			}
		}
		return
	}
	count.trades++
	if m[1]&extendedHours != 0 {
		return
	}
	price := int64(binary.LittleEndian.Uint64(m[22:30]))
	if price <= 0 {
		return
	}
	book[s] = append(list, trade{id, price, binary.LittleEndian.Uint32(m[18:22]), m[1]})
}

// packet unwraps Ethernet, IPv4, UDP and the IEX transport header.
func packet(p []byte) {
	if len(p) < 34 || p[12] != 8 || p[13] != 0 || p[23] != 17 {
		return
	}
	i := 14 + int(p[14]&15)*4 + 8
	if len(p) < i+40 || binary.LittleEndian.Uint16(p[i+2:]) != 0x8003 {
		return
	}
	n := int(binary.LittleEndian.Uint16(p[i+14:]))
	i += 40
	for ; n > 0 && i+2 <= len(p); n-- {
		l := int(binary.LittleEndian.Uint16(p[i:]))
		i += 2
		if i+l > len(p) {
			return
		}
		message(p[i : i+l])
		i += l
	}
}

// read walks the pcapng blocks; type 6 holds a captured packet.
func read(r io.Reader) error {
	br := bufio.NewReaderSize(r, 1<<20)
	h := make([]byte, 8)
	buf := make([]byte, 1<<16)
	first := true
	for {
		if _, err := io.ReadFull(br, h); err == io.EOF {
			return nil
		} else if err != nil {
			return err
		}
		typ, l := binary.LittleEndian.Uint32(h), int(binary.LittleEndian.Uint32(h[4:]))
		if first && typ != 0x0a0d0d0a {
			return fmt.Errorf("not a pcapng file: %x", typ)
		}
		first = false
		if l < 12 || l > 1<<24 {
			return fmt.Errorf("bad block length %d", l)
		}
		if l-8 > len(buf) {
			buf = make([]byte, l-8)
		}
		b := buf[:l-8]
		if _, err := io.ReadFull(br, b); err != nil {
			return err
		}
		if typ == 6 && len(b) >= 24 {
			c := int(binary.LittleEndian.Uint32(b[12:]))
			if 20+c <= len(b) {
				packet(b[20 : 20+c])
				count.packets++
			}
		}
	}
}

// bars turns the kept trades into [open, high, low, close, priced trades, volume].
func bars() map[string][]float64 {
	out := map[string][]float64{}
	for s, list := range book {
		var o, h, l, c, n, v int64
		for _, t := range list {
			v += int64(t.size)
			if t.flags&oddLot != 0 {
				continue
			}
			if n == 0 {
				o, h, l = t.price, t.price, t.price
			}
			h, l, c = max(h, t.price), min(l, t.price), t.price
			n++
		}
		if n > 0 {
			out[s] = []float64{float64(o) / 1e4, float64(h) / 1e4, float64(l) / 1e4, float64(c) / 1e4, float64(n), float64(v)}
		}
	}
	return out
}

func main() {
	if len(os.Args) != 2 {
		log.Fatal("usage: iex symbols.txt < file.pcap")
	}
	s, err := os.ReadFile(os.Args[1])
	if err != nil {
		log.Fatal(err)
	}
	for _, t := range strings.Fields(string(s)) {
		book[t] = nil
	}
	err = read(os.Stdin)
	ev := string(events)
	res := map[string]any{
		"attribution": "Data provided for free by IEX. By accessing or using IEX Historical Data, you agree to the IEX Historical Data Terms of Use.",
		"terms":       "https://www.iex.io/legal/hist-data-terms",
		"packets":     count.packets,
		"messages":    count.messages,
		"trades":      count.trades,
		"breaks":      count.breaks,
		"events":      ev,
		// the regular session must both start (R) and end (M) inside the file
		"complete": err == nil && strings.Contains(ev, "R") && strings.Contains(ev, "M"),
		"p":        bars(),
	}
	if err != nil {
		res["error"] = err.Error()
	}
	json.NewEncoder(os.Stdout).Encode(res)
	if err != nil {
		log.Fatal(err)
	}
}
