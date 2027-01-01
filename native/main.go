// Windows launcher for the bundled mihomo library. VPN sessions use one
// private control connection, never the REST config/reload/upgrade endpoints.
package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"time"
	"unsafe"

	"github.com/metacubex/mihomo/adapter/outboundgroup"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/listener"
	"github.com/metacubex/mihomo/tunnel"
	"golang.org/x/sys/windows"
)

const group = "ASTRAL-VPN"
const device = "AstralVPN"

type object = map[string]any
type request struct {
	Proxies []object
	VK      bool
}

func main() {
	home := flag.String("d", "", "data directory")
	file := flag.String("f", "", "config file")
	test := flag.Bool("t", false, "check proxy config")
	version := flag.Bool("v", false, "show version")
	vpn := flag.Int("astral-vpn", 0, "Astral control port")
	check := flag.Bool("check-vpn", false, "validate VPN request from stdin without changing the network")
	flag.Parse()
	if *version {
		fmt.Println("Mihomo", C.Version)
		return
	}
	if *vpn != 0 {
		if err := serve(*vpn); err != nil {
			os.Exit(1)
		}
		return
	}
	if *check {
		cfg, err := parseVPN(bufio.NewReader(os.Stdin))
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		json.NewEncoder(os.Stdout).Encode(cfg.General.Tun)
		return
	}
	if *home == "" || *file == "" {
		flag.Usage()
		os.Exit(2)
	}
	C.SetHomeDir(*home)
	C.SetConfig(*file)
	cfg, err := executor.Parse()
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if *test {
		return
	}
	hub.ApplyConfig(cfg)
	defer executor.Shutdown()
	exit := make(chan os.Signal, 1)
	signal.Notify(exit, os.Interrupt)
	<-exit
}

func safeOptions(value any) bool {
	switch x := value.(type) {
	case object:
		for k, v := range x {
			switch strings.ToLower(k) {
			case "certificate", "private-key-path", "ca", "ca-str", "client-cert", "client-key", "dialer-proxy", "interface-name", "routing-mark", "path-to-key", "ech-opts", "ip-routing", "amnezia-wg-option":
				return false
			case "private-key":
				// WireGuard keys are inline base64, TLS client keys may be paths.
				if x["type"] != "wireguard" {
					return false
				}
			}
			if !safeOptions(v) {
				return false
			}
		}
	case []any:
		for _, v := range x {
			if !safeOptions(v) {
				return false
			}
		}
	}
	return true
}

func parseVPN(in *bufio.Reader) (*config.Config, error) {
	var req request
	if err := json.NewDecoder(io.LimitReader(in, 8<<20)).Decode(&req); err != nil || len(req.Proxies) == 0 {
		return nil, errors.New("нет серверов VPN")
	}
	names := []string{}
	for _, p := range req.Proxies {
		name, _ := p["name"].(string)
		switch p["type"] {
		case "ss", "ssr", "vmess", "vless", "trojan", "hysteria", "hysteria2", "tuic", "wireguard", "socks5", "http", "anytls", "snell":
		default:
			return nil, errors.New("неподдерживаемый тип сервера")
		}
		switch strings.ToUpper(name) {
		case "", group, "DIRECT", "GLOBAL", "PASS", "REJECT", "REJECT-DROP", "COMPATIBLE":
			return nil, errors.New("недопустимое имя сервера")
		}
		if !safeOptions(p) {
			return nil, errors.New("VPN не поддерживает внешние файлы и цепочки серверов")
		}
		names = append(names, name)
	}
	rules := []string{"MATCH," + group, "MATCH,REJECT"}
	if req.VK {
		exe, err := os.Executable()
		if err != nil {
			return nil, err
		}
		relay := filepath.Join(filepath.Dir(exe), "astral-relay.exe")
		if strings.Contains(relay, ",") {
			return nil, errors.New("переместите Астрал в папку без запятых")
		}
		rules = append([]string{"PROCESS-PATH," + relay + ",DIRECT"}, rules...)
	}
	dns := []string{"https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query"}
	data := object{
		"mode": "rule", "ipv6": true, "log-level": "warning", "allow-lan": false,
		"profile":      object{"store-selected": false, "store-fake-ip": false},
		"proxies":      req.Proxies,
		"proxy-groups": []object{{"name": group, "type": "select", "proxies": names}},
		"rules":        rules,
		"tun": object{"enable": true, "device": device, "stack": "mixed", "mtu": 1500,
			"auto-route": true, "strict-route": true, "auto-detect-interface": true,
			"dns-hijack": []string{"any:53", "tcp://any:53", "[::]:53", "tcp://[::]:53"}},
		"dns": object{"enable": true, "ipv6": true, "enhanced-mode": "fake-ip",
			"fake-ip-range": "198.18.0.1/16", "fake-ip-range6": "fdfe:dcba:9876::1/64",
			"default-nameserver":      []string{"1.1.1.1", "8.8.8.8"},
			"nameserver":              []string{dns[0] + "#" + group, dns[1] + "#" + group},
			"proxy-server-nameserver": dns},
	}
	b, err := json.Marshal(data)
	if err != nil {
		return nil, err
	}
	cfg, err := executor.ParseWithBytes(b)
	if err != nil {
		return nil, errors.New("ошибка параметров сервера VPN")
	}
	return cfg, nil
}

var bestInterface = windows.NewLazySystemDLL("iphlpapi.dll").NewProc("GetBestInterfaceEx")

func routed(v6 bool) bool {
	nic, err := net.InterfaceByName(device)
	if err != nil || nic.Flags&net.FlagUp == 0 {
		return false
	}
	var idx uint32
	check := func(addr unsafe.Pointer) bool {
		code, _, _ := bestInterface.Call(uintptr(addr), uintptr(unsafe.Pointer(&idx)))
		return code == 0 && int(idx) == nic.Index
	}
	for _, ip := range [][4]byte{{1, 1, 1, 1}, {208, 67, 222, 222}} {
		if !check(unsafe.Pointer(&windows.RawSockaddrInet4{Family: windows.AF_INET, Addr: ip})) {
			return false
		}
	}
	if v6 && !check(unsafe.Pointer(&windows.RawSockaddrInet6{Family: windows.AF_INET6, Addr: [16]byte{0x26, 6, 0x47, 0, 0x47, 0, 15: 1}})) {
		return false
	}
	return true
}

func serve(port int) error {
	conn, err := net.DialTimeout("tcp4", fmt.Sprintf("127.0.0.1:%d", port), 5*time.Second)
	if err != nil {
		return err
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(25 * time.Second))
	fail := func(msg string) error { fmt.Fprintln(conn, msg); return errors.New(msg) }
	// Consume the request before reporting launch errors. Closing a Windows
	// TCP socket with pending input can discard the error response.
	in := bufio.NewReader(conn)
	limited := bufio.NewReader(io.LimitReader(in, 8<<20))
	frame, err := limited.ReadBytes('\n')
	if err != nil {
		return fail("Повреждён запрос VPN")
	}
	if !windows.GetCurrentProcessToken().IsElevated() {
		return fail("Для VPN нужны права администратора")
	}
	if _, err := net.InterfaceByName(device); err == nil {
		return fail("Адаптер AstralVPN уже используется")
	}
	dir, err := os.MkdirTemp("", "astral-vpn-")
	if err != nil {
		return fail("Не удалось создать каталог VPN")
	}
	defer os.Remove(dir)
	C.SetHomeDir(dir)
	cfg, err := parseVPN(bufio.NewReader(bytes.NewReader(frame)))
	if err != nil {
		return fail(err.Error())
	}
	executor.ApplyConfig(cfg, true)
	defer executor.Shutdown()
	tun := listener.GetTunConf()
	if !tun.Enable {
		return fail("Не удалось создать адаптер Wintun. Проверьте драйверы и другие VPN.")
	}
	v6 := len(tun.Inet6Address) > 0
	for i := 0; i < 50 && !routed(v6); i++ {
		time.Sleep(100 * time.Millisecond)
	}
	if !routed(v6) {
		return fail("Windows не направила трафик через AstralVPN. Отключите другие VPN.")
	}
	conn.SetDeadline(time.Time{})
	if _, err := fmt.Fprintln(conn, "READY"); err != nil {
		return err
	}
	// Loss of the GUI closes the connection and tears the adapter down, too.
	done := make(chan struct{})
	go func() { commands(in, conn); close(done) }()
	ticker := time.NewTicker(3 * time.Second)
	defer ticker.Stop()
	for {
		select {
		case <-done:
			return nil
		case <-ticker.C:
			if !routed(v6) {
				return errors.New("route lost")
			}
		}
	}
}

func commands(in io.Reader, out io.Writer) {
	proxies := tunnel.Proxies()
	selector := proxies[group].Adapter().(*outboundgroup.Selector)
	dec, enc := json.NewDecoder(in), json.NewEncoder(out)
	for {
		var cmd struct{ Action, Name string }
		if dec.Decode(&cmd) != nil {
			return
		}
		result := -1
		switch cmd.Action {
		case "select":
			if selector.Set(cmd.Name) == nil {
				result = 0
			}
		case "delay":
			if p := proxies[cmd.Name]; p != nil {
				ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
				ms, err := p.URLTest(ctx, "http://www.gstatic.com/generate_204", nil)
				cancel()
				if err == nil {
					result = int(ms)
				}
			}
		}
		if enc.Encode(result) != nil {
			return
		}
	}
}
