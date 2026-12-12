// zipsa-rar: RAR 읽기 도우미 (집사가 부른다). github.com/nwaples/rardecode (BSD-2-Clause) 사용.
// 솔리드·RAR5·나눠진 RAR(part1.rar…)·비밀번호 RAR을 읽는다.
//
//	zipsa-rar list    <archive>             항목을 한 줄에 하나씩 JSON으로
//	zipsa-rar extract <archive> <job.json>   job: [{"i":번호,"path":"써 넣을 절대 경로"}...] (경로는 집사가 안전하게 정한 것)
//	zipsa-rar cat     <archive> <번호>        항목 내용을 표준 출력으로
//	zipsa-rar test    <archive>             모든 항목을 끝까지 풀어 체크섬 확인 (진행: "p <바이트>")
//
// 비밀번호는 표준 입력으로 받는다(명령줄·파일에 남기지 않음). 비어 있으면 비밀번호 없음.
// 종료 코드: 0 성공 · 1 그 밖 오류 · 2 비밀번호 필요 · 3 비밀번호 틀림 · 4 파일 손상(체크섬)
package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"github.com/nwaples/rardecode/v2"
)

type item struct {
	I     int    `json:"i"`
	Name  string `json:"name"`
	Size  int64  `json:"size"`
	Dir   bool   `json:"dir"`
	Mtime int64  `json:"mtime"`
	Enc   bool   `json:"enc"`
	Solid bool   `json:"solid"`
}

type job struct {
	I    int    `json:"i"`
	Path string `json:"path"`
}

func fail(err error) {
	fmt.Fprintln(os.Stderr, err)
	switch {
	case errors.Is(err, rardecode.ErrBadPassword):
		os.Exit(3)
	case errors.Is(err, rardecode.ErrArchiveEncrypted), errors.Is(err, rardecode.ErrArchivedFileEncrypted):
		os.Exit(2)
	case errors.Is(err, rardecode.ErrBadFileChecksum):
		os.Exit(4)
	}
	os.Exit(1)
}

func password() string {
	b, _ := io.ReadAll(io.LimitReader(os.Stdin, 4096))
	return strings.TrimRight(string(b), "\r\n")
}

func open(name, pass string) *rardecode.ReadCloser {
	var opts []rardecode.Option
	if pass != "" {
		opts = append(opts, rardecode.Password(pass))
	}
	r, err := rardecode.OpenReader(name, opts...)
	if err != nil {
		fail(err)
	}
	return r
}

func list(name, pass string) {
	r := open(name, pass)
	defer r.Close()
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	enc := json.NewEncoder(out)
	for i := 0; ; i++ {
		h, err := r.Next() // 솔리드면 앞 항목을 풀어 가며 넘어간다
		if err == io.EOF {
			return
		}
		if err != nil {
			out.Flush()
			fail(err)
		}
		size := h.UnPackedSize
		if h.UnKnownSize {
			size = -1
		}
		enc.Encode(item{i, h.Name, size, h.IsDir, h.ModificationTime.Unix(), h.Encrypted, h.Solid})
	}
}

func extract(name, jobFile, pass string) {
	data, err := os.ReadFile(jobFile)
	if err != nil {
		fail(err)
	}
	var jobs []job
	if err := json.Unmarshal(data, &jobs); err != nil {
		fail(err)
	}
	want := map[int]string{}
	for _, j := range jobs {
		want[j.I] = j.Path
	}
	r := open(name, pass)
	defer r.Close()
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	var done int64
	last := time.Now()
	buf := make([]byte, 1<<20)
	for i := 0; len(want) > 0; i++ {
		h, err := r.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			out.Flush()
			fail(err)
		}
		target, ok := want[i]
		if !ok {
			continue
		}
		delete(want, i)
		if h.IsDir {
			os.MkdirAll(target, 0o755)
			continue
		}
		os.MkdirAll(filepath.Dir(target), 0o755)
		tmp := target + ".zipsa-part"
		f, err := os.Create(tmp)
		if err != nil {
			fail(err)
		}
		for {
			n, rerr := r.Read(buf)
			if n > 0 {
				if _, werr := f.Write(buf[:n]); werr != nil {
					f.Close()
					os.Remove(tmp)
					fail(werr)
				}
				done += int64(n)
				if time.Since(last) > 150*time.Millisecond {
					fmt.Fprintf(out, "p %d\n", done)
					out.Flush()
					last = time.Now()
				}
			}
			if rerr == io.EOF {
				break
			}
			if rerr != nil {
				f.Close()
				os.Remove(tmp)
				out.Flush()
				fail(rerr)
			}
		}
		f.Close()
		os.Remove(target)
		if err := os.Rename(tmp, target); err != nil {
			fail(err)
		}
		if !h.ModificationTime.IsZero() {
			os.Chtimes(target, h.ModificationTime, h.ModificationTime)
		}
		fmt.Fprintf(out, "p %d\nf %d\n", done, i)
		out.Flush()
	}
}

func cat(name, index, pass string) {
	n, err := strconv.Atoi(index)
	if err != nil {
		fail(err)
	}
	r := open(name, pass)
	defer r.Close()
	for i := 0; ; i++ {
		_, err := r.Next()
		if err != nil {
			if err == io.EOF {
				err = errors.New("entry not found")
			}
			fail(err)
		}
		if i == n {
			if _, err := io.Copy(os.Stdout, r); err != nil {
				fail(err)
			}
			return
		}
	}
}

func test(name, pass string) {
	r := open(name, pass)
	defer r.Close()
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	var done int64
	last := time.Now()
	buf := make([]byte, 1<<20)
	for {
		h, err := r.Next()
		if err == io.EOF {
			fmt.Fprintf(out, "p %d\n", done)
			return
		}
		if err != nil {
			out.Flush()
			fail(err)
		}
		if h.IsDir {
			continue
		}
		for {
			n, rerr := r.Read(buf)
			done += int64(n)
			if time.Since(last) > 150*time.Millisecond {
				fmt.Fprintf(out, "p %d\n", done)
				out.Flush()
				last = time.Now()
			}
			if rerr == io.EOF {
				break
			}
			if rerr != nil {
				out.Flush()
				fail(fmt.Errorf("%s: %w", h.Name, rerr))
			}
		}
	}
}

func main() {
	if len(os.Args) < 3 {
		fmt.Fprintln(os.Stderr, "usage: zipsa-rar list|extract|cat <archive> [job.json|index]")
		os.Exit(1)
	}
	pass := password()
	switch os.Args[1] {
	case "list":
		list(os.Args[2], pass)
	case "extract":
		if len(os.Args) < 4 {
			fail(errors.New("missing job file"))
		}
		extract(os.Args[2], os.Args[3], pass)
	case "test":
		test(os.Args[2], pass)
	case "cat":
		if len(os.Args) < 4 {
			fail(errors.New("missing index"))
		}
		cat(os.Args[2], os.Args[3], pass)
	default:
		fail(errors.New("unknown command " + os.Args[1]))
	}
}
