// Linux loopback HTTP/1.1 client. Each worker owns a persistent connection.
package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"sort"
	"time"
)

const parallel = 8

type contacts struct {
	Contacts *[]json.RawMessage
	CursorAt *int64
}

func valid(path string, body []byte) bool {
	if path == "/api/recent-contacts" {
		var data contacts
		return json.Unmarshal(body, &data) == nil && data.CursorAt != nil && data.Contacts != nil && len(*data.Contacts) == 0
	}
	return bytes.Contains(body, []byte("Lead capture form")) && bytes.Contains(body, []byte("<form")) && bytes.Contains(body, []byte("</html>"))
}

type sample struct {
	Count int   `json:"count"`
	P50   int64 `json:"p50_us"`
	P95   int64 `json:"p95_us"`
	P99   int64 `json:"p99_us"`
}

func summary(us []int64) sample {
	sort.Slice(us, func(i, j int) bool { return us[i] < us[j] })
	n := len(us)
	if n == 0 {
		log.Fatal("no completed requests")
	}
	return sample{n, us[(n*50-1)/100], us[(n*95-1)/100], us[(n*99-1)/100]}
}
func main() {
	addr := "127.0.0.1:" + os.Args[1]
	duration, err := time.ParseDuration(os.Args[2])
	if err != nil {
		log.Fatal(err)
	}
	routes := os.Args[3:]
	requests := make([][]byte, len(routes))
	for i, path := range routes {
		requests[i] = []byte(fmt.Sprintf("GET %s HTTP/1.1\r\nHost: %s\r\nConnection: keep-alive\r\n\r\n", path, addr))
	}
	type result struct {
		times  [][]int64
		finish time.Time
	}
	done := make(chan result, parallel)
	start := time.Now().Add(1500 * time.Millisecond)
	deadline := start.Add(duration)
	for id := 0; id < parallel; id++ {
		go func(i int) {
			c, err := net.DialTimeout("tcp", addr, 2*time.Second)
			if err != nil {
				log.Fatal(err)
			}
			defer c.Close()
			reader := bufio.NewReader(c)
			times := make([][]int64, len(routes))
			var last time.Time
			for {
				now := time.Now()
				if !now.Before(deadline) {
					break
				}
				c.SetDeadline(now.Add(5 * time.Second))
				if _, err := c.Write(requests[i]); err != nil {
					log.Fatal(err)
				}
				resp, err := http.ReadResponse(reader, nil)
				if err != nil {
					log.Fatal(err)
				}
				body, err := io.ReadAll(resp.Body)
				resp.Body.Close()
				last = time.Now()
				if err != nil || resp.StatusCode != 200 || !valid(routes[i], body) {
					log.Fatalf("invalid %s status=%d bytes=%d err=%v", routes[i], resp.StatusCode, len(body), err)
				}
				if !now.Before(start) {
					times[i] = append(times[i], last.Sub(now).Microseconds())
				}
				i = (i + 1) % len(routes)
			}
			done <- result{times, last}
		}(id % len(routes))
	}
	time.Sleep(time.Until(start))
	fmt.Println("MEASURE")
	times := make([][]int64, len(routes))
	end := deadline
	for i := 0; i < parallel; i++ {
		r := <-done
		if r.finish.After(end) {
			end = r.finish
		}
		for j, t := range r.times {
			times[j] = append(times[j], t...)
		}
	}
	perRoute := map[string]sample{}
	var all []int64
	for i, path := range routes {
		perRoute[path] = summary(times[i])
		all = append(all, times[i]...)
	}
	seconds := end.Sub(start).Seconds()
	json.NewEncoder(os.Stdout).Encode(map[string]any{"routes": perRoute, "all": summary(all), "seconds": seconds, "rps": float64(len(all)) / seconds})
}
