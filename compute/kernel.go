package main

import "C"
import "unsafe"

//export edges
func edges(ptr *C.uchar, length C.uint) C.uint {
	const width = 1920
	if length != width*1080 {
		return ^C.uint(0)
	}
	data := unsafe.Slice(ptr, int(length))
	var count C.uint
	for y := 1; y < 1079; y++ {
		for x := 1; x < width-1; x++ {
			i := y*width + x
			lap := 4*int(data[i]) - int(data[i-1]) - int(data[i+1]) - int(data[i-width]) - int(data[i+width])
			if lap > 128 || lap < -128 {
				count++
			}
		}
	}
	return count
}
func main() {}
