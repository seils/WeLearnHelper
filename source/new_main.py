import sys
import traceback
import os
import json
import requests
import re
import base64
import random
import time
import queue
import threading
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QLabel, QLineEdit, QPushButton, QTextEdit, QComboBox,
                             QListWidget, QListWidgetItem, QMessageBox, QGroupBox,
                             QSpinBox, QTabWidget, QCheckBox, QGridLayout, QProgressBar)
from PyQt5.QtCore import QThread, pyqtSignal, Qt, QTimer
from PyQt5.QtGui import QIcon, QPixmap


APP_ICON_B64 = ''


def _app_icon():
    try:
        data = base64.b64decode(APP_ICON_B64)
        pix = QPixmap()
        pix.loadFromData(data, 'PNG')
        if not pix.isNull():
            return QIcon(pix)
    except Exception:
        pass
    return QIcon()


def play_dingdong():
    try:
        import ctypes
        import math
        import struct
        import wave
        import tempfile
        path = os.path.join(tempfile.gettempdir(), 'welearn_dingdong.wav')
        if not os.path.exists(path):
            sr = 44100

            def tone(freq, dur):
                n = int(sr * dur)
                out = bytearray()
                for i in range(n):
                    env = min(1.0, i / (0.008 * sr), (n - i) / (0.05 * sr))
                    v = int(0.4 * 32767 * env * math.sin(2 * math.pi * freq * i / sr))
                    out += struct.pack('<h', v)
                return bytes(out)

            data = tone(880.0, 0.16) + tone(660.0, 0.3)
            with wave.open(path, 'wb') as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes(data)
        ctypes.windll.winmm.PlaySoundW(ctypes.c_wchar_p(path), None, 0x20001)
    except Exception:
        pass


class LoginThread(QThread):
    login_result = pyqtSignal(bool, str)

    def __init__(self, username, password, session):
        super().__init__()
        self.username = username
        self.password = password
        self.session = session

    def to_hex_byte_array(self, byte_array: bytes) -> str:
        return ''.join([f'{byte:02x}' for byte in byte_array])

    def generate_cipher_text(self, password: str):
        T0 = int(round(time.time() * 1000))
        P = password.encode('utf-8')
        V = (T0 >> 16) & 0xFF
        for byte in P:
            V ^= byte
        remainder = V % 100
        T1 = int((T0 // 100) * 100 + remainder)
        P1 = self.to_hex_byte_array(P)
        S = f"{T1}*" + P1
        E = base64.b64encode(S.encode('utf-8')).decode('utf-8')
        return [E, str(T1)]

    def run(self):
        try:
            response = self.session.get(
                "https://welearn.sflep.com/user/prelogin.aspx?loginret=http://welearn.sflep.com/user/loginredirect.aspx",
                timeout=10
            )
            if response.status_code != 200:
                self.login_result.emit(False, f"网络请求失败，状态码: {response.status_code}")
                return
            url_parts = response.url.split("%26")
            if len(url_parts) < 7:
                self.login_result.emit(False, "登录URL格式异常")
                return
            code_challenge = url_parts[4].split("%3D")[1] if len(url_parts[4].split("%3D")) > 1 else ""
            state = url_parts[6].split("%3D")[1] if len(url_parts[6].split("%3D")) > 1 else ""
            rturl = (f"/connect/authorize/callback?client_id=welearn_web&redirect_uri=https%3A%2F%2Fwelearn.sflep.com%2Fsignin-sflep"
                     f"&response_type=code&scope=openid%20profile%20email%20phone%20address&code_challenge={code_challenge}"
                     f"&code_challenge_method=S256&state={state}&x-client-SKU=ID_NET472&x-client-ver=6.32.1.0")
            enpwd = self.generate_cipher_text(self.password)
            form_data = {
                "rturl": rturl,
                "account": self.username,
                "pwd": enpwd[0],
                "ts": enpwd[1]
            }
            response = self.session.post(
                "https://sso.sflep.com/idsvr/account/login",
                data=form_data,
                timeout=10
            )
            if response.status_code != 200:
                self.login_result.emit(False, f"登录请求失败，状态码: {response.status_code}")
                return
            result = response.json()
            code = result.get("code", -1)
            if code == 1:
                self.login_result.emit(False, "帐号或密码错误")
                return
            self.session.get(
                "https://welearn.sflep.com/user/prelogin.aspx?loginret=http://welearn.sflep.com/user/loginredirect.aspx",
                timeout=10
            )
            if code == 0:
                self.login_result.emit(True, "登录成功")
            else:
                self.login_result.emit(False, "登录失败")
        except Exception as e:
            self.login_result.emit(False, f"登录过程中发生错误: {str(e)}")


class CourseThread(QThread):
    course_result = pyqtSignal(bool, list, str)

    def __init__(self, session):
        super().__init__()
        self.session = session

    def run(self):
        try:
            url = "https://welearn.sflep.com/ajax/authCourse.aspx?action=gmc"
            response = self.session.get(
                url,
                headers={"Referer": "https://welearn.sflep.com/2019/student/index.aspx"},
                timeout=10
            )
            if response.status_code != 200:
                self.course_result.emit(False, [], f"获取课程失败，状态码: {response.status_code}")
                return
            data = response.json()
            if not data.get("clist"):
                self.course_result.emit(False, [], "没有找到课程")
                return
            self.course_result.emit(True, data["clist"], "获取课程成功")
        except Exception as e:
            self.course_result.emit(False, [], f"获取课程列表失败: {str(e)}")


class UnitsThread(QThread):
    units_result = pyqtSignal(bool, list, str)

    def __init__(self, session, cid):
        super().__init__()
        self.session = session
        self.cid = cid

    def run(self):
        try:
            url = f"https://welearn.sflep.com/student/course_info.aspx?cid={self.cid}"
            response = self.session.get(url, timeout=10)
            if response.status_code != 200:
                self.units_result.emit(False, [], f"获取课程信息失败，状态码: {response.status_code}")
                return
            uid_match = re.search(r'"uid":\s*(\d+),', response.text)
            classid_match = re.search(r'"classid":"(\w+)"', response.text)
            if not uid_match or not classid_match:
                self.units_result.emit(False, [], "无法解析课程信息")
                return
            uid = uid_match.group(1)
            classid = classid_match.group(1)
            url = 'https://welearn.sflep.com/ajax/StudyStat.aspx'
            response = self.session.get(
                url,
                params={'action': 'courseunits', 'cid': self.cid, 'uid': uid},
                headers={'Referer': 'https://welearn.sflep.com/2019/student/course_info.aspx'},
                timeout=10
            )
            if response.status_code != 200:
                self.units_result.emit(False, [], f"获取单元信息失败，状态码: {response.status_code}")
                return
            data = response.json()
            if 'info' not in data:
                self.units_result.emit(False, [], "单元信息格式错误")
                return
            result_data = {'uid': uid, 'classid': classid, 'units': data['info']}
            self.units_result.emit(True, [result_data], "获取单元信息成功")
        except Exception as e:
            self.units_result.emit(False, [], f"获取课程单元失败: {str(e)}")


class LeavesThread(QThread):
    leaves_result = pyqtSignal(bool, list, str)

    def __init__(self, session, cid, uid, classid, units, unit_idx):
        super().__init__()
        self.session = session
        self.cid = cid
        self.uid = uid
        self.classid = classid
        self.units = units
        self.unit_idx = unit_idx

    def run(self):
        try:
            url = 'https://welearn.sflep.com/ajax/StudyStat.aspx'
            headers = {"Referer": f"https://welearn.sflep.com/2019/student/course_info.aspx?cid={self.cid}"}
            if self.unit_idx == -1:
                indexes = list(range(len(self.units)))
            else:
                indexes = [self.unit_idx]
            out = []
            for ui in indexes:
                params = {
                    'action': 'scoLeaves',
                    'cid': self.cid,
                    'uid': self.uid,
                    'unitidx': ui,
                    'classid': self.classid
                }
                response = self.session.get(url, params=params, headers=headers, timeout=15)
                data = response.json()
                unit_name = ''
                if 0 <= ui < len(self.units):
                    unit_name = self.units[ui].get('name', '')
                for chapter in data.get('info', []):
                    chapter = dict(chapter)
                    chapter['_unit_index'] = ui
                    chapter['_unit_name'] = unit_name
                    out.append(chapter)
            self.leaves_result.emit(True, out, f"获取到 {len(out)} 个小节")
        except Exception as e:
            self.leaves_result.emit(False, [], f"获取小节失败: {str(e)}")


class TimeThread(QThread):
    progress_update = pyqtSignal(str, str)
    study_finished = pyqtSignal(dict)
    progress_changed = pyqtSignal(int)

    def __init__(self, session, cid, uid, classid, chapters, time_config, concurrency=1):
        super().__init__()
        self.session = session
        self.cid = cid
        self.uid = uid
        self.classid = classid
        self.chapters = chapters
        self.time_config = time_config
        self.concurrency = max(1, int(concurrency))
        self._lock = threading.Lock()
        self._success = 0
        self._fail = 0
        self._resp_info = {}
        self._note = {}
        self._fraction = {}
        self._total = max(1, len(chapters))

    def _emit_progress(self):
        with self._lock:
            done = sum(self._fraction.values())
        v = int(round(100.0 * done / self._total))
        self.progress_changed.emit(max(0, min(100, v)))

    def generate_learning_time(self):
        if isinstance(self.time_config, tuple):
            lo, hi = self.time_config
            if lo > hi:
                lo, hi = hi, lo
            return random.randint(lo, hi)
        return self.time_config

    def _post(self, session, payload, headers, tries=3):
        url = "https://welearn.sflep.com/Ajax/SCO.aspx"
        for i in range(tries):
            try:
                r = session.post(url, data=payload, headers=headers, timeout=25)
                j = {}
                try:
                    j = r.json()
                except Exception:
                    pass
                return r.status_code, j, r.text
            except Exception:
                if i == tries - 1:
                    return None, None, ''
                time.sleep(2)
        return None, None, ''

    def _debug_log(self, scoid, lines):
        try:
            d = os.path.join(os.environ.get('APPDATA', ''), 'WeLearnHelper')
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, 'debug.log'), 'a', encoding='utf-8') as f:
                f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {scoid}: {'; '.join(lines)}\n")
        except Exception:
            pass

    def simulate_learning(self, session, learning_time, chapter):
        scoid = chapter['id']
        info = []
        try:
            common = {'uid': self.uid, 'cid': self.cid, 'scoid': scoid}
            headers = {'Referer': 'https://welearn.sflep.com/student/StudyCourse.aspx'}
            code, j0, txt = self._post(session, {
                **common, 'action': 'startsco160928', 'classid': self.classid,
                'tid': '-1', 'nocache': str(random.random())
            }, headers)
            if code is None:
                info.append('startsco 网络异常')
                self._resp_info[scoid] = '; '.join(info)
                self._debug_log(scoid, info)
                return False
            timelitsec = int(j0.get('timelitsec') or 0)
            used = int(j0.get('useSeconds') or 0)
            info.append(f"start ret={j0.get('ret')} 上限={timelitsec}秒 已用={used}秒")
            if j0.get('ret') != 0:
                self._resp_info[scoid] = '; '.join(info)
                self._debug_log(scoid, info)
                return False
            session_time = 0
            total_time = used
            endcaltime = 'true' if (timelitsec != 0 and used >= timelitsec) else 'false'
            if timelitsec > 0:
                remaining = timelitsec - used
                if remaining <= 0:
                    learning_time = 0
                    info.append('已达该节点时长上限')
                    self._note[scoid] = '这个节点已经刷满了，不用再刷'
                elif learning_time > remaining:
                    learning_time = remaining
                    info.append(f'按上限截断为{learning_time}秒')
                    self._note[scoid] = f'这个节点最多还能刷 {remaining} 秒，已自动按上限来'
            for current_time in range(1, learning_time + 1):
                if self.isInterruptionRequested():
                    self._resp_info[scoid] = '; '.join(info)
                    return False
                time.sleep(1)
                if learning_time > 0:
                    with self._lock:
                        self._fraction[scoid] = min(1.0, current_time / float(learning_time))
                    self._emit_progress()
                if current_time % 60 == 0:
                    code, jk, ktxt = self._post(session, {
                        **common, 'action': 'keepsco_with_getticket_with_updatecmitime',
                        'session_time': session_time, 'total_time': total_time,
                        'timelimitsec': timelitsec, 'endcaltime': endcaltime,
                        'nocache': str(random.random())
                    }, headers)
                    if code is None:
                        info.append(f"keep {current_time}s 网络异常，稍后自动重试")
                    elif jk.get('ret') in (0, 1):
                        secs = int(jk.get('seconds') or 0)
                        session_time += secs
                        total_time += secs
                        if secs:
                            info.append(f"keep {current_time}s +{secs}s")
                    else:
                        info.append(f"keep ret={jk.get('ret')} {jk.get('mess', '')}")
                    if timelitsec != 0 and total_time >= timelitsec:
                        endcaltime = 'true'
            code, js, stxt = self._post(session, {
                **common, 'action': 'savescoinfo160928',
                'progress': '100', 'crate': '100', 'status': 'unknown',
                'cstatus': 'completed', 'trycount': '0',
                'tid': '-1', 'endcaltime': endcaltime,
                'nocache': str(random.random())
            }, headers, tries=4)
            if code is None:
                info.append('save 网络异常')
                self._resp_info[scoid] = '; '.join(info)
                self._debug_log(scoid, info)
                return False
            secs = 0
            try:
                secs = int(js.get('seconds') or 0)
            except Exception:
                pass
            info.append(f"save ret={js.get('ret')} +{secs}s")
            self._resp_info[scoid] = '; '.join(info)
            self._debug_log(scoid, info)
            return js.get('ret') == 0
        except Exception as e:
            info.append(f"异常:{e}")
            self._resp_info[scoid] = '; '.join(info)
            self._debug_log(scoid, info)
            return False

    def run(self):
        q = queue.Queue()
        for ch in self.chapters:
            q.put(ch)
        self.progress_changed.emit(0)

        def worker():
            sess = requests.Session()
            try:
                sess.headers.update(self.session.headers)
                sess.cookies.update(self.session.cookies)
            except Exception:
                pass
            while not self.isInterruptionRequested():
                try:
                    chapter = q.get_nowait()
                except queue.Empty:
                    return
                location = chapter.get("location", "未知小节")
                if chapter.get('isvisible') == 'false':
                    self.progress_update.emit("skip", f"[跳过-未开放] {location}")
                    with self._lock:
                        self._fraction[chapter.get('id')] = 1.0
                    self._emit_progress()
                    continue
                try:
                    learning_time = self.generate_learning_time()
                    self.progress_update.emit("start", f"[刷时长] {location} - 时长: {learning_time}秒")
                    t0 = time.time()
                    ok = self.simulate_learning(sess, learning_time, chapter)
                    elapsed = int(round(time.time() - t0))
                    with self._lock:
                        if ok:
                            self._success += 1
                        else:
                            self._fail += 1
                    note = self._note.get(chapter.get('id'))
                    if note:
                        self.progress_update.emit("skip", f"[提示] {note}")
                    if ok:
                        self.progress_update.emit("finish", f"[完成] {location} - 用时 {elapsed} 秒")
                    else:
                        self.progress_update.emit("error", f"[失败] {location} - 用时 {elapsed} 秒")
                except Exception:
                    with self._lock:
                        self._fail += 1
                    self.progress_update.emit("error", f"[失败] {location} - 请求出错")
                with self._lock:
                    self._fraction[chapter.get('id')] = 1.0
                self._emit_progress()

        try:
            n = min(self.concurrency, len(self.chapters)) or 1
            workers = [threading.Thread(target=worker, daemon=True) for _ in range(n)]
            for t in workers:
                t.start()
            for t in workers:
                t.join()
            self.progress_changed.emit(100)
            result = {
                'way1_succeed': self._success,
                'way1_failed': self._fail,
                'way2_succeed': self._success,
                'way2_failed': self._fail
            }
            self.study_finished.emit(result)
        except Exception as e:
            self.progress_update.emit("error", f"刷时长过程中发生错误: {str(e)}")
            self.study_finished.emit({'way1_succeed': self._success, 'way1_failed': self._fail, 'way2_succeed': self._success, 'way2_failed': self._fail})


class WorkThread(QThread):
    progress_update = pyqtSignal(str, str)
    study_finished = pyqtSignal(dict)
    progress_changed = pyqtSignal(int)

    def __init__(self, session, cid, uid, classid, chapters, accuracy_config):
        super().__init__()
        self.session = session
        self.cid = cid
        self.uid = uid
        self.classid = classid
        self.chapters = chapters
        self.accuracy_config = accuracy_config
        self._done = 0
        self._total = max(1, len(chapters))

    def _tick(self):
        self._done += 1
        v = int(round(100.0 * self._done / self._total))
        self.progress_changed.emit(max(0, min(100, v)))

    def _post(self, session, payload, headers, tries=3):
        url = "https://welearn.sflep.com/Ajax/SCO.aspx"
        for i in range(tries):
            try:
                r = session.post(url, data=payload, headers=headers, timeout=25)
                j = {}
                try:
                    j = r.json()
                except Exception:
                    pass
                return r.status_code, j, r.text
            except Exception:
                if i == tries - 1:
                    return None, None, ''
                time.sleep(2)
        return None, None, ''

    def _submit_course_progress(self, scoid, accuracy):
        way1_succeed, way1_failed, way2_succeed, way2_failed = 0, 0, 0, 0
        headers = {
            "Referer": f"https://welearn.sflep.com/Student/StudyCourse.aspx?cid={self.cid}&classid={self.classid}&sco={scoid}"
        }
        try:
            code, j0, txt = self._post(self.session, {
                "action": "startsco160928", "cid": self.cid, "scoid": scoid, "uid": self.uid,
                "classid": self.classid, "tid": "-1", "nocache": str(random.random())
            }, headers)
            if code is None or j0.get('ret') != 0:
                return 0, 1, 0, 1
            data = ('{"cmi":{"completion_status":"completed","interactions":[],"launch_data":"","progress_measure":"1",'
                    f'"score":{{"scaled":"{accuracy}","raw":"100"}},"session_time":"0","success_status":"unknown",'
                    '"total_time":"0","mode":"normal"},"adl":{"data":[]},"cci":{"data":[],"service":{"dictionary":'
                    '{"headword":"","short_cuts":""},"new_words":[],"notes":[],"writing_marking":[],"record":'
                    '{"files":[]},"play":{"offline_media_id":"9999"}},"retry_count":"0","submit_time":""}}[INTERACTIONINFO]')
            code, j1, txt = self._post(self.session, {
                "action": "setscoinfo", "cid": self.cid, "scoid": scoid, "uid": self.uid, "tid": "-1",
                "data": data, "isend": "false", "nocache": str(random.random())
            }, headers)
            if code is not None and j1.get('ret') == 0:
                way1_succeed = 1
            else:
                way1_failed = 1
            code, j2, txt = self._post(self.session, {
                "action": "savescoinfo160928", "cid": self.cid, "scoid": scoid, "uid": self.uid,
                "progress": "100", "crate": accuracy, "tid": "-1", "status": "unknown",
                "cstatus": "completed", "trycount": "0", "endcaltime": "false", "nocache": str(random.random())
            }, headers)
            if code is not None and j2.get('ret') == 0:
                way2_succeed = 1
            else:
                way2_failed = 1
        except Exception:
            way1_failed = 1
            way2_failed = 1
        return way1_succeed, way1_failed, way2_succeed, way2_failed

    def run(self):
        way1_succeed = way1_failed = way2_succeed = way2_failed = 0
        self.progress_changed.emit(0)
        try:
            for chapter in self.chapters:
                if self.isInterruptionRequested():
                    break
                location = chapter.get("location", "未知小节")
                if chapter.get('isvisible') == 'false':
                    self.progress_update.emit("skip", f"[跳过-未开放] {location}")
                    self._tick()
                    continue
                if "未" in chapter.get("iscomplete", ""):
                    self.progress_update.emit("start", f"[进行] {location}")
                    if isinstance(self.accuracy_config, tuple):
                        lo, hi = self.accuracy_config
                        if lo > hi:
                            lo, hi = hi, lo
                        accuracy = str(random.randint(lo, hi))
                    else:
                        accuracy = str(self.accuracy_config)
                    result = self._submit_course_progress(chapter["id"], accuracy)
                    way1_succeed += result[0]
                    way1_failed += result[1]
                    way2_succeed += result[2]
                    way2_failed += result[3]
                    msg = f"[完成] {location} - 正确率: {accuracy}%"
                    msg += " (步骤1:成功)" if result[0] == 1 else " (步骤1:失败)"
                    msg += " (步骤2:成功)" if result[2] == 1 else " (步骤2:失败)"
                    self.progress_update.emit("finish", msg)
                else:
                    self.progress_update.emit("completed", f"[已完成] {location}")
                self._tick()
            self.progress_changed.emit(100)
            self.study_finished.emit({
                'way1_succeed': way1_succeed, 'way1_failed': way1_failed,
                'way2_succeed': way2_succeed, 'way2_failed': way2_failed
            })
        except Exception as e:
            self.progress_update.emit("error", f"学习过程中发生错误: {str(e)}")
            self.study_finished.emit({'way1_succeed': 0, 'way1_failed': 0, 'way2_succeed': 0, 'way2_failed': 0})


class WeLearnUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        self.courses = []
        self.current_course = None
        self.current_units = []
        self.uid = ""
        self.classid = ""
        self.leaves = []
        self.worker = None
        self.logged_in = False
        self.cfg_path = self._cfg_path()
        self.saved_login = self._load_login()
        self.init_ui()
        if self.saved_login.get('username') and self.saved_login.get('password') and self.saved_login.get('auto_login', True):
            QTimer.singleShot(400, self.do_login)

    def _cfg_path(self):
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        d = os.path.join(base, 'WeLearnHelper')
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
        return os.path.join(d, 'login.json')

    def _load_login(self):
        try:
            with open(self.cfg_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_login(self):
        data = {
            'username': self.username_input.text().strip(),
            'password': base64.b64encode(self.password_input.text().strip().encode('utf-8')).decode('ascii'),
            'auto_login': True
        }
        try:
            with open(self.cfg_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass

    def _clear_login(self):
        try:
            if os.path.exists(self.cfg_path):
                os.remove(self.cfg_path)
        except Exception:
            pass

    def clear_remember(self):
        self._clear_login()
        self.remember_check.setChecked(False)
        self.password_input.clear()
        self.log('已清除本地保存的登录信息')
        QMessageBox.information(self, '提示', '已清除本地保存的登录信息')

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.requestInterruption()
            self.worker.quit()
            self.worker.wait(3000)
        event.accept()

    def init_ui(self):
        self.setWindowTitle("WeLearn 学习助手")
        self.setWindowIcon(_app_icon())
        self.setGeometry(120, 80, 1020, 780)
        self.setStyleSheet("""
            QMainWindow { background: #eef2f8; }
            QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; font-size: 14px; color: #1f2d3d; }
            QProgressBar { border: 1px solid #d5deea; border-radius: 8px; background: #eef2f8; text-align: center; color: #1f2d3d; font-weight: bold; }
            QProgressBar::chunk { background: #1a73e8; border-radius: 7px; }
            QTabWidget::pane { border: 1px solid #e2e8f0; border-radius: 12px; background: #ffffff; top: -1px; }
            QTabBar::tab { background: transparent; color: #7b8aa0; padding: 9px 22px; margin-right: 4px; border-radius: 8px; }
            QTabBar::tab:selected { background: #e8f0fe; color: #1a73e8; font-weight: bold; }
            QTabBar::tab:hover { color: #1a73e8; }
            QGroupBox { background: #fbfdff; border: 1px solid #e3e9f2; border-radius: 12px; margin-top: 14px; padding: 18px 14px 12px 14px; font-weight: bold; color: #2b3a4f; }
            QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 6px; background: #fbfdff; color: #1a73e8; }
            QPushButton { background: #1a73e8; border: none; color: white; padding: 9px 18px; font-size: 14px; margin: 3px 2px; border-radius: 8px; font-weight: bold; }
            QPushButton:hover { background: #155fc0; }
            QPushButton:pressed { background: #0f4a96; }
            QPushButton:disabled { background: #c8d3e0; color: #f4f7fb; }
            QPushButton[secondary="true"] { background: #eef2f8; color: #47607a; font-weight: normal; }
            QPushButton[secondary="true"]:hover { background: #dfe7f1; }
            QPushButton[secondary="true"]:disabled { background: #eef2f8; color: #b3c0d0; }
            QLineEdit, QComboBox, QSpinBox { border: 1px solid #d5deea; border-radius: 8px; padding: 7px 10px; background: #fbfcfe; }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 1px solid #1a73e8; }
            QListWidget { border: 1px solid #dde5f0; border-radius: 10px; background: #ffffff; padding: 4px; outline: 0; }
            QListWidget::item { padding: 6px 4px; border-radius: 6px; }
            QListWidget::item:selected { background: #e8f0fe; color: #1a73e8; }
            QTextEdit { border: 1px solid #dde5f0; border-radius: 10px; background: #fbfcfe; font-family: Consolas, "Microsoft YaHei UI", monospace; font-size: 12px; padding: 8px; }
            QCheckBox { spacing: 6px; background: transparent; }
            QLabel { background: transparent; }
        """)
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setSpacing(10)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(_app_icon().pixmap(54, 54))
        header.addWidget(logo)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("WeLearn 学习助手")
        title.setStyleSheet("font-size: 22px; font-weight: bold; color: #1b2a41;")
        subtitle = QLabel("选课 · 选单元 · 勾小节 · 自动刷时长")
        subtitle.setStyleSheet("font-size: 12px; color: #7b8aa0;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        layout.addLayout(header)
        self.tab_widget = QTabWidget()
        layout.addWidget(self.tab_widget)

        login_tab = QWidget()
        self.setup_login_tab(login_tab)
        self.tab_widget.addTab(login_tab, "登录")
        study_tab = QWidget()
        self.setup_study_tab(study_tab)
        self.tab_widget.addTab(study_tab, "设置")
        log_tab = QWidget()
        self.setup_log_tab(log_tab)
        self.tab_widget.addTab(log_tab, "日志")

    def setup_login_tab(self, parent):
        outer = QVBoxLayout(parent)
        outer.setContentsMargins(60, 36, 60, 24)
        outer.setSpacing(14)
        group = QGroupBox("登录信息")
        group.setMaximumWidth(620)
        gl = QVBoxLayout(group)
        gl.setContentsMargins(22, 26, 22, 18)
        gl.setSpacing(12)
        u = QHBoxLayout()
        u.setSpacing(10)
        lbl_u = QLabel("用户名:")
        lbl_u.setFixedWidth(64)
        u.addWidget(lbl_u)
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("请输入用户名")
        self.username_input.setMinimumHeight(36)
        u.addWidget(self.username_input, 1)
        gl.addLayout(u)
        p = QHBoxLayout()
        p.setSpacing(10)
        lbl_p = QLabel("密码:")
        lbl_p.setFixedWidth(64)
        p.addWidget(lbl_p)
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("请输入密码")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setMinimumHeight(36)
        p.addWidget(self.password_input, 1)
        gl.addLayout(p)
        self.login_btn = QPushButton("登录")
        self.login_btn.setMinimumHeight(40)
        self.login_btn.clicked.connect(self.do_login)
        gl.addWidget(self.login_btn)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.remember_check = QCheckBox("记住密码，下次自动登录")
        self.remember_check.setChecked(True)
        row.addWidget(self.remember_check)
        row.addStretch()
        self.clear_remember_btn = QPushButton("清除已记住的登录信息")
        self.clear_remember_btn.setProperty("secondary", True)
        self.clear_remember_btn.clicked.connect(self.clear_remember)
        row.addWidget(self.clear_remember_btn)
        gl.addLayout(row)
        if self.saved_login.get('username'):
            self.username_input.setText(str(self.saved_login.get('username', '')))
        if self.saved_login.get('password'):
            try:
                self.password_input.setText(base64.b64decode(self.saved_login['password']).decode('utf-8'))
            except Exception:
                pass
            self.remember_check.setChecked(bool(self.saved_login.get('auto_login', True)))
        self.login_status = QLabel("未登录")
        self.login_status.setStyleSheet("color: #7b8aa0; font-size: 12px;")
        gl.addWidget(self.login_status)
        outer.addWidget(group, 0, Qt.AlignHCenter)
        outer.addStretch()

    def setup_study_tab(self, parent):
        layout = QVBoxLayout(parent)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        course_group = QGroupBox("课程选择")
        cg = QVBoxLayout(course_group)
        cg.setContentsMargins(14, 22, 14, 12)
        cg.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("当前课程："))
        self.current_course_label = QLabel("未选择")
        self.current_course_label.setStyleSheet("color: #1a73e8; font-weight: bold;")
        row.addWidget(self.current_course_label)
        row.addStretch()
        self.refresh_courses_btn = QPushButton("刷新课程列表")
        self.refresh_courses_btn.clicked.connect(self.refresh_courses)
        self.refresh_courses_btn.setEnabled(False)
        self.refresh_courses_btn.setFixedWidth(140)
        row.addWidget(self.refresh_courses_btn)
        self.select_course_btn = QPushButton("选择课程")
        self.select_course_btn.clicked.connect(self.select_course)
        self.select_course_btn.setEnabled(False)
        self.select_course_btn.setFixedWidth(110)
        row.addWidget(self.select_course_btn)
        cg.addLayout(row)
        self.courses_list = QListWidget()
        self.courses_list.setFixedHeight(118)
        cg.addWidget(self.courses_list)
        layout.addWidget(course_group)

        study_group = QGroupBox("学习设置")
        sg = QVBoxLayout(study_group)
        sg.setContentsMargins(14, 22, 14, 14)
        sg.setSpacing(10)

        r0 = QHBoxLayout()
        r0.setSpacing(8)
        r0.addWidget(QLabel("学习模式："))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["刷时长模式", "刷作业模式"])
        self.mode_combo.setFixedWidth(130)
        r0.addWidget(self.mode_combo)
        r0.addSpacing(14)
        r0.addWidget(QLabel("单元选择："))
        self.unit_combo = QComboBox()
        self.unit_combo.setEnabled(False)
        r0.addWidget(self.unit_combo, 1)
        self.load_leaves_btn = QPushButton("读取小节列表")
        self.load_leaves_btn.clicked.connect(self.load_leaves)
        self.load_leaves_btn.setEnabled(False)
        self.load_leaves_btn.setFixedWidth(130)
        r0.addWidget(self.load_leaves_btn)
        sg.addLayout(r0)

        r1 = QHBoxLayout()
        r1.setSpacing(8)
        r1.addWidget(QLabel("小节列表（勾选要刷的部分）："))
        r1.addStretch()
        self.check_all_btn = QPushButton("全选")
        self.check_all_btn.clicked.connect(self.check_all)
        self.check_all_btn.setFixedWidth(84)
        self.check_all_btn.setProperty("secondary", True)
        r1.addWidget(self.check_all_btn)
        self.uncheck_all_btn = QPushButton("取消全选")
        self.uncheck_all_btn.clicked.connect(self.uncheck_all)
        self.uncheck_all_btn.setFixedWidth(96)
        self.uncheck_all_btn.setProperty("secondary", True)
        r1.addWidget(self.uncheck_all_btn)
        sg.addLayout(r1)

        self.leaves_list = QListWidget()
        self.leaves_list.setMinimumHeight(150)
        sg.addWidget(self.leaves_list)

        opts = QHBoxLayout()
        opts.setSpacing(12)
        self.time_group = QGroupBox("时长设置")
        tgl = QVBoxLayout(self.time_group)
        tgl.setContentsMargins(14, 22, 14, 12)
        tgl.setSpacing(10)
        trow0 = QHBoxLayout()
        trow0.setSpacing(8)
        trow0.addWidget(QLabel("模式"))
        self.time_mode_combo = QComboBox()
        self.time_mode_combo.addItems(["固定时长", "随机时长"])
        self.time_mode_combo.setFixedWidth(116)
        trow0.addWidget(self.time_mode_combo)
        trow0.addSpacing(16)
        trow0.addWidget(QLabel("固定"))
        self.fixed_time_spin = QSpinBox()
        self.fixed_time_spin.setRange(1, 3600)
        self.fixed_time_spin.setValue(30)
        self.fixed_time_spin.setSuffix("秒")
        self.fixed_time_spin.setFixedWidth(98)
        trow0.addWidget(self.fixed_time_spin)
        trow0.addSpacing(16)
        trow0.addWidget(QLabel("并发数"))
        self.concurrency_spin = QSpinBox()
        self.concurrency_spin.setRange(1, 5)
        self.concurrency_spin.setValue(3)
        self.concurrency_spin.setFixedWidth(70)
        self.concurrency_spin.setToolTip("同时刷几个小节，上限5")
        trow0.addWidget(self.concurrency_spin)
        trow0.addStretch(1)
        tgl.addLayout(trow0)
        trow1 = QHBoxLayout()
        trow1.setSpacing(8)
        trow1.addWidget(QLabel("随机最小"))
        self.min_time_spin = QSpinBox()
        self.min_time_spin.setRange(1, 3600)
        self.min_time_spin.setValue(10)
        self.min_time_spin.setSuffix("秒")
        self.min_time_spin.setFixedWidth(98)
        trow1.addWidget(self.min_time_spin)
        trow1.addSpacing(16)
        trow1.addWidget(QLabel("随机最大"))
        self.max_time_spin = QSpinBox()
        self.max_time_spin.setRange(1, 3600)
        self.max_time_spin.setValue(30)
        self.max_time_spin.setSuffix("秒")
        self.max_time_spin.setFixedWidth(98)
        trow1.addWidget(self.max_time_spin)
        trow1.addStretch(1)
        tgl.addLayout(trow1)

        self.acc_group = QGroupBox("正确率设置")
        agl = QVBoxLayout(self.acc_group)
        agl.setContentsMargins(14, 22, 14, 12)
        agl.setSpacing(10)
        arow0 = QHBoxLayout()
        arow0.setSpacing(8)
        arow0.addWidget(QLabel("模式"))
        self.accuracy_mode_combo = QComboBox()
        self.accuracy_mode_combo.addItems(["固定正确率", "随机正确率"])
        self.accuracy_mode_combo.setFixedWidth(116)
        arow0.addWidget(self.accuracy_mode_combo)
        arow0.addSpacing(16)
        arow0.addWidget(QLabel("固定"))
        self.fixed_accuracy_spin = QSpinBox()
        self.fixed_accuracy_spin.setRange(0, 100)
        self.fixed_accuracy_spin.setValue(100)
        self.fixed_accuracy_spin.setSuffix("%")
        self.fixed_accuracy_spin.setFixedWidth(86)
        arow0.addWidget(self.fixed_accuracy_spin)
        arow0.addStretch(1)
        agl.addLayout(arow0)
        arow1 = QHBoxLayout()
        arow1.setSpacing(8)
        arow1.addWidget(QLabel("随机最小"))
        self.min_accuracy_spin = QSpinBox()
        self.min_accuracy_spin.setRange(0, 100)
        self.min_accuracy_spin.setValue(70)
        self.min_accuracy_spin.setSuffix("%")
        self.min_accuracy_spin.setFixedWidth(86)
        arow1.addWidget(self.min_accuracy_spin)
        arow1.addSpacing(16)
        arow1.addWidget(QLabel("随机最大"))
        self.max_accuracy_spin = QSpinBox()
        self.max_accuracy_spin.setRange(0, 100)
        self.max_accuracy_spin.setValue(100)
        self.max_accuracy_spin.setSuffix("%")
        self.max_accuracy_spin.setFixedWidth(86)
        arow1.addWidget(self.max_accuracy_spin)
        arow1.addStretch(1)
        agl.addLayout(arow1)
        opts.addWidget(self.time_group, 3)
        opts.addWidget(self.acc_group, 2)
        sg.addLayout(opts)

        self.start_btn = QPushButton("开始学习")
        self.start_btn.clicked.connect(self.start_study)
        self.start_btn.setEnabled(False)
        self.start_btn.setMinimumHeight(42)
        sg.addWidget(self.start_btn)
        layout.addWidget(study_group)
        layout.addStretch()

    def setup_log_tab(self, parent):
        layout = QVBoxLayout(parent)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(QLabel("总进度："))
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setFixedHeight(28)
        top.addWidget(self.progress_bar, 1)
        layout.addLayout(top)
        self.progress_text = QTextEdit()
        self.progress_text.setReadOnly(True)
        layout.addWidget(self.progress_text)

    def log(self, message):
        self.progress_text.append(message)
        sb = self.progress_text.verticalScrollBar()
        sb.setValue(sb.maximum())

    def do_login(self):
        username = self.username_input.text().strip()
        password = self.password_input.text().strip()
        if not username or not password:
            QMessageBox.warning(self, "提示", "请输入用户名和密码")
            return
        self.login_btn.setEnabled(False)
        self.login_btn.setText("登录中...")
        self.worker = LoginThread(username, password, self.session)
        self.worker.login_result.connect(self.on_login_result)
        self.worker.start()

    def on_login_result(self, success, message):
        self.login_btn.setEnabled(True)
        self.login_btn.setText("登录")
        self.login_status.setText(message)
        if success:
            self.logged_in = True
            self.refresh_courses_btn.setEnabled(True)
            if self.remember_check.isChecked():
                self._save_login()
            else:
                self._clear_login()
            self.log("登录成功")
            QMessageBox.information(self, "成功", message)
        else:
            self.login_status.setText("登录失败: " + message)
            self.log("登录失败: " + message)
            QMessageBox.warning(self, "失败", message)

    def refresh_courses(self):
        self.refresh_courses_btn.setEnabled(False)
        self.refresh_courses_btn.setText("获取中...")
        self.worker = CourseThread(self.session)
        self.worker.course_result.connect(self.on_courses_result)
        self.worker.start()

    def on_courses_result(self, success, courses, message):
        self.refresh_courses_btn.setEnabled(True)
        self.refresh_courses_btn.setText("刷新课程列表")
        if success:
            self.courses = courses
            self.courses_list.clear()
            for course in courses:
                item = QListWidgetItem(f"{course['name']} (完成度: {course['per']})")
                item.setData(Qt.UserRole, course)
                self.courses_list.addItem(item)
            self.select_course_btn.setEnabled(True)
            self.log(f"获取到 {len(courses)} 门课程")
        else:
            self.log("获取课程列表失败: " + message)
            QMessageBox.warning(self, "失败", message)

    def select_course(self):
        item = self.courses_list.currentItem()
        if not item:
            QMessageBox.warning(self, "提示", "请选择一门课程")
            return
        self.current_course = item.data(Qt.UserRole)
        self.current_course_label.setText(self.current_course['name'])
        self.unit_combo.setEnabled(False)
        self.load_leaves_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.leaves_list.clear()
        self.worker = UnitsThread(self.session, self.current_course['cid'])
        self.worker.units_result.connect(self.on_units_result)
        self.worker.start()

    def on_units_result(self, success, units_data, message):
        if not success:
            self.log("获取单元失败: " + message)
            QMessageBox.warning(self, "失败", message)
            return
        data = units_data[0]
        self.uid = data['uid']
        self.classid = data['classid']
        self.current_units = data['units']
        self.unit_combo.clear()
        self.unit_combo.addItem("全部单元", -1)
        for i, unit in enumerate(self.current_units):
            name = unit.get('name', f'单元 {i+1}')
            status = "已开放" if unit.get('visible') == 'true' else "未开放"
            self.unit_combo.addItem(f"单元 {i+1}: {name} [{status}]", i)
        self.unit_combo.setEnabled(True)
        self.load_leaves_btn.setEnabled(True)
        self.log(f"获取到 {len(self.current_units)} 个单元")

    def load_leaves(self):
        unit_idx = self.unit_combo.currentData()
        self.load_leaves_btn.setEnabled(False)
        self.leaves_list.clear()
        self.leaves = []
        self.log("正在读取小节列表...")
        self.worker = LeavesThread(self.session, self.current_course['cid'], self.uid,
                                   self.classid, self.current_units, unit_idx)
        self.worker.leaves_result.connect(self.on_leaves_result)
        self.worker.start()

    def on_leaves_result(self, success, chapters, message):
        self.load_leaves_btn.setEnabled(True)
        if not success:
            self.log("读取小节失败: " + message)
            QMessageBox.warning(self, "失败", message)
            return
        self.leaves = chapters
        self.leaves_list.clear()
        for ch in chapters:
            location = ch.get('location', '未知小节')
            vis = "" if ch.get('isvisible') != 'false' else " [未开放]"
            comp = ch.get('iscomplete', '')
            unit_name = ch.get('_unit_name', '')
            prefix = f"[{unit_name}] " if ch.get('_unit_index') != self.unit_combo.currentData() else ""
            item = QListWidgetItem(f"{prefix}{ch.get('_unit_index', 0)+1}. {location} [{comp}]{vis}")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, ch)
            self.leaves_list.addItem(item)
        self.start_btn.setEnabled(True)
        self.log(message)

    def check_all(self):
        for i in range(self.leaves_list.count()):
            self.leaves_list.item(i).setCheckState(Qt.Checked)

    def uncheck_all(self):
        for i in range(self.leaves_list.count()):
            self.leaves_list.item(i).setCheckState(Qt.Unchecked)

    def start_study(self):
        if not self.current_course:
            QMessageBox.warning(self, "提示", "请先选择课程")
            return
        self.progress_text.clear()
        self.progress_bar.setValue(0)
        self.tab_widget.setCurrentIndex(2)
        selected = []
        for i in range(self.leaves_list.count()):
            item = self.leaves_list.item(i)
            if item.checkState() == Qt.Checked:
                selected.append(item.data(Qt.UserRole))
        if not selected:
            QMessageBox.warning(self, "提示", "请至少在列表中勾选一个小节")
            self.tab_widget.setCurrentIndex(1)
            return
        self.start_btn.setEnabled(False)
        mode = self.mode_combo.currentText()
        self.log(f"已选 {len(selected)} 个小节，开始{mode}...")
        if mode == "刷时长模式":
            if self.time_mode_combo.currentText() == "固定时长":
                time_config = self.fixed_time_spin.value()
            else:
                lo, hi = self.min_time_spin.value(), self.max_time_spin.value()
                if lo > hi:
                    lo, hi = hi, lo
                    self.log(f"随机时长下限大于上限，已自动交换为 {lo}-{hi} 秒")
                time_config = (lo, hi)
            self.worker = TimeThread(self.session, self.current_course['cid'], self.uid, self.classid, selected, time_config, self.concurrency_spin.value())
        else:
            if self.accuracy_mode_combo.currentText() == "固定正确率":
                accuracy_config = self.fixed_accuracy_spin.value()
            else:
                lo, hi = self.min_accuracy_spin.value(), self.max_accuracy_spin.value()
                if lo > hi:
                    lo, hi = hi, lo
                    self.log(f"随机正确率下限大于上限，已自动交换为 {lo}-{hi}")
                accuracy_config = (lo, hi)
            self.worker = WorkThread(self.session, self.current_course['cid'], self.uid,
                                     self.classid, selected, accuracy_config)
        self.worker.progress_update.connect(self.on_progress)
        self.worker.progress_changed.connect(self.on_progress_changed)
        self.worker.study_finished.connect(self.on_finished)
        self.worker.start()

    def on_progress(self, status, message):
        self.log(message)

    def on_progress_changed(self, value):
        self.progress_bar.setValue(int(value))

    def on_finished(self, result):
        self.start_btn.setEnabled(True)
        self.progress_bar.setValue(100)
        threading.Thread(target=play_dingdong, daemon=True).start()
        s1 = result.get('way1_succeed', 0)
        f1 = result.get('way1_failed', 0)
        s2 = result.get('way2_succeed', 0)
        f2 = result.get('way2_failed', 0)
        if self.mode_combo.currentText() == "刷时长模式":
            msg = f"成功 {s1} 个小节，失败 {f1} 个小节"
        else:
            msg = f"步骤1 成功 {s1} / 失败 {f1}，步骤2 成功 {s2} / 失败 {f2}"
        self.log("\n学习结束：" + msg)
        if s1 + s2 == 0 and f1 + f2 > 0:
            QMessageBox.warning(self, "结束", msg)
        else:
            QMessageBox.information(self, "完成", msg)


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(_app_icon())
    window = WeLearnUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    try:
        main()
    except Exception:
        try:
            with open(r'D:\dsh\welearn-helper\run-log.txt', 'w', encoding='utf-8') as f:
                f.write(traceback.format_exc())
        except Exception:
            pass
        raise
