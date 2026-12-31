package main

import (
	"bytes"
	"encoding/binary"
	"reflect"
	"testing"
)

var le = binary.LittleEndian

func msg(kind, flags byte, sym string, size uint32, price int64, id uint64) []byte {
	m := make([]byte, 38)
	m[0], m[1] = kind, flags
	copy(m[10:18], (sym + "        ")[:8])
	le.PutUint32(m[18:], size)
	le.PutUint64(m[22:], uint64(price))
	le.PutUint64(m[30:], id)
	return m
}

func event(e byte) []byte { return []byte{'S', e, 0, 0, 0, 0, 0, 0, 0, 0} }

func block(typ uint32, body []byte) []byte {
	for len(body)%4 != 0 {
		body = append(body, 0)
	}
	b := le.AppendUint32(le.AppendUint32(nil, typ), uint32(len(body)+12))
	return le.AppendUint32(append(b, body...), uint32(len(body)+12))
}

// capture wraps messages the way IEX's file does: pcapng, Ethernet, IPv4, UDP, IEX-TP.
func capture(msgs ...[]byte) []byte {
	th := make([]byte, 40)
	le.PutUint16(th[2:], 0x8003)
	le.PutUint16(th[14:], uint16(len(msgs)))
	pl := th
	for _, m := range msgs {
		pl = append(le.AppendUint16(pl, uint16(len(m))), m...)
	}
	p := make([]byte, 42)
	p[12], p[14], p[23] = 8, 0x45, 17
	p = append(p, pl...)
	epb := make([]byte, 20)
	le.PutUint32(epb[12:], uint32(len(p)))
	return block(6, append(epb, p...))
}

func TestRead(t *testing.T) {
	book = map[string][]trade{"AAPL": nil, "QUIET": nil}
	events, count.packets = nil, 0
	file := block(0x0a0d0d0a, make([]byte, 16))
	file = append(file, capture(
		event('O'), event('S'),
		msg('T', extendedHours, "AAPL", 100, 9990000, 1), // before the open
		event('R'),
		msg('T', 0, "AAPL", 100, 1000000, 2),
		msg('T', oddLot, "AAPL", 7, 5000000, 3), // odd lot: volume only
		msg('T', 0, "AAPL", 200, 1100000, 4),
		msg('T', 0, "ZZZ", 100, 1, 5), // not one of ours
	)...)
	file = append(file, capture(
		msg('T', 0, "AAPL", 100, 900000, 6),
		msg('T', 0, "AAPL", 100, 1050000, 7),
		msg('T', 0, "AAPL", 300, 2000000, 8), // a mistake, taken back below
		msg('B', 0, "AAPL", 300, 2000000, 8),
		event('M'),
		msg('T', extendedHours, "AAPL", 100, 3000000, 9), // after the close
		event('E'), event('C'),
	)...)
	if err := read(bytes.NewReader(file)); err != nil || count.packets != 2 || string(events) != "OSRMEC" {
		t.Fatal(err, count, string(events))
	}
	want := map[string][]float64{"AAPL": {100, 110, 90, 105, 4, 507}}
	if got := bars(); !reflect.DeepEqual(got, want) {
		t.Fatal(got)
	}
}
