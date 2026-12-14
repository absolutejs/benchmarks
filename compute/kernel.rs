const WIDTH: usize = 1920;
const SIZE: usize = WIDTH * 1080;

#[cfg(target_arch = "wasm32")]
#[no_mangle]
pub static mut FRAME: [u8; SIZE] = [0; SIZE];

// The benchmark caller supplies exactly one contiguous grayscale frame.
#[no_mangle]
pub unsafe extern "C" fn edges(ptr: *const u8, len: u32) -> u32 {
    if len as usize != SIZE {
        return u32::MAX;
    }
    let data = std::slice::from_raw_parts(ptr, SIZE);
    let mut count = 0;
    for y in 1..1079 {
        for x in 1..WIDTH - 1 {
            let i = y * WIDTH + x;
            let lap = 4 * data[i] as i32
                - data[i - 1] as i32
                - data[i + 1] as i32
                - data[i - WIDTH] as i32
                - data[i + WIDTH] as i32;
            count += (lap.abs() > 128) as u32;
        }
    }
    count
}
