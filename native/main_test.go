package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"strings"
	"testing"
	"time"

	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/tunnel"
)

type samplePacket chan struct{}

func (p samplePacket) Data() []byte                                   { return []byte("no-direct") }
func (p samplePacket) WriteBack(b []byte, addr net.Addr) (int, error) { return len(b), nil }
func (p samplePacket) Drop()                                          { close(p) }
func (p samplePacket) LocalAddr() net.Addr {
	return &net.UDPAddr{IP: net.IPv4(198, 18, 0, 1), Port: 34892}
}

// Feed the actual mihomo TUN handlers in memory. Do not change host routes.
func TestVPN(t *testing.T) {
	C.SetHomeDir(t.TempDir())
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "CONNECT" || r.Host != "192.0.2.2:443" {
			t.Errorf("unexpected request %s %s", r.Method, r.Host)
			return
		}
		c, _, err := w.(http.Hijacker).Hijack()
		if err != nil {
			t.Error(err)
			return
		}
		defer c.Close()
		fmt.Fprint(c, "HTTP/1.1 200 OK\r\n\r\nvia-selected-server")
	}))
	defer server.Close()
	data, _ := json.Marshal(request{Proxies: []object{
		{"name": "first", "type": "socks5", "server": "127.0.0.1", "port": 1, "udp": true},
		{"name": "second", "type": "http", "server": "127.0.0.1", "port": server.Listener.Addr().(*net.TCPAddr).Port},
	}})
	cfg, err := parseVPN(bufio.NewReader(bytes.NewReader(data)))
	if err != nil {
		t.Fatal(err)
	}
	tun := cfg.General.Tun
	if !tun.Enable || !tun.AutoRoute || !tun.AutoDetectInterface || !tun.StrictRoute || tun.Device != device || len(tun.DNSHijack) < 2 || !cfg.DNS.Enable || cfg.General.MixedPort != 0 || cfg.Controller.ExternalController != "" {
		t.Fatal("not a full VPN configuration")
	}
	if len(cfg.Rules) != 2 || cfg.Rules[0].Adapter() != group || cfg.Rules[1].Adapter() != "REJECT" {
		t.Fatal("unexpected rules")
	}
	cfg.General.Tun.Enable = false
	executor.ApplyConfig(cfg, true)
	defer executor.Shutdown()
	if !tunnel.Proxies()[group].SupportUDP() {
		t.Fatal("first should allow UDP")
	}
	var out bytes.Buffer
	commands(strings.NewReader("{\"action\":\"select\",\"name\":\"DIRECT\"}\n{\"action\":\"select\",\"name\":\"second\"}\n"), &out)
	if out.String() != "-1\n0\n" || tunnel.Proxies()[group].SupportUDP() {
		t.Fatal("incorrect selection", out.String())
	}
	a, b := net.Pipe()
	defer b.Close()
	b.SetDeadline(time.Now().Add(4 * time.Second))
	go tunnel.Tunnel.HandleTCPConn(a, &C.Metadata{Type: C.TUN, NetWork: C.TCP, SrcIP: netip.MustParseAddr("198.18.0.1"), SrcPort: 30001, DstIP: netip.MustParseAddr("192.0.2.2"), DstPort: 443})
	go b.Write([]byte("test"))
	payload := make([]byte, len("via-selected-server"))
	if _, err := io.ReadFull(b, payload); err != nil || string(payload) != "via-selected-server" {
		t.Fatal("TCP tunnel", err, string(payload))
	}
	target, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer target.Close()
	packet := make(samplePacket)
	tunnel.Tunnel.HandleUDPPacket(packet, &C.Metadata{Type: C.TUN, NetWork: C.UDP, SrcIP: netip.MustParseAddr("198.18.0.1"), SrcPort: 34892, DstIP: netip.MustParseAddr("127.0.0.1"), DstPort: uint16(target.LocalAddr().(*net.UDPAddr).Port)})
	select {
	case <-packet:
	case <-time.After(4 * time.Second):
		t.Fatal("UDP not handled")
	}
	target.SetReadDeadline(time.Now().Add(400 * time.Millisecond))
	if _, _, err := target.ReadFrom(make([]byte, 128)); err == nil {
		t.Fatal("UDP bypassed VPN")
	}
}
