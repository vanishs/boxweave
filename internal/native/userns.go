package native

import "syscall"

// See PROC_USER_INIT_INO in include/uapi/linux/nsfs.h. Incus uses the same
// inode check for RunningInUserNS before refusing unix-char mode/uid/gid.
const procUserInitIno = 0xEFFFFFFD

// HostInUserNS reports whether this controller process is in a user
// namespace. Observation failure matches Incus and is treated as not nested.
func HostInUserNS() bool {
	return hostInUserNS(syscall.Stat)
}

func hostInUserNS(stat func(string, *syscall.Stat_t) error) bool {
	var st syscall.Stat_t
	if err := stat("/proc/self/ns/user", &st); err != nil {
		return false
	}
	return st.Ino != procUserInitIno
}

func unixCharUserNSBlocked(d map[string]string) bool {
	return d["type"] == "unix-char" && (d["mode"] != "" || d["uid"] != "" || d["gid"] != "")
}
