package main

import "testing"

func TestResponseValidation(t *testing.T) {
	for _, body := range []string{`{}`, `{"contacts":null,"cursorAt":12}`, `{"contacts":[{}],"cursorAt":1}`, `{"contacts":[]}`, `{"contacts":[],"cursorAt":1.5}`} {
		if valid("/api/recent-contacts", []byte(body)) {
			t.Fatal(body)
		}
	}
	if !valid("/api/recent-contacts", []byte(`{"contacts":[],"cursorAt":1234}`)) {
		t.Fatal("valid API response rejected")
	}
	if valid("/vue", []byte("<form>Lead capture form")) || !valid("/vue", []byte("<html><form>Lead capture form</form></html>")) {
		t.Fatal("HTML checks")
	}
}

func TestNearestRank(t *testing.T) {
	us := make([]int64, 100)
	for i := range us {
		us[i] = int64(100 - i)
	}
	got := summary(us)
	if got != (sample{100, 50, 95, 99}) {
		t.Fatal(got)
	}
}
