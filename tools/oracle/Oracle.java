// RMC 1.1.4 실제 jar 의 ShotCodec 을 그대로 호출해서, 우리가 만든 JSON 이 '진짜 모드 코드'에서 읽히는지 확인하는 개발용 도구.
// (게임/마인크래프트 없이 jar + gson 만으로 실행됩니다. jar 는 이 저장소에 포함하지 않습니다.)
//
// 사용:
//   javac -cp RMC_JAR:GSON_JAR -d out Oracle.java
//   java  -cp out:RMC_JAR:GSON_JAR Oracle check  샷.json [다시저장.json]
//   java  -cp out:RMC_JAR:GSON_JAR Oracle batch  폴더        # 폴더의 모든 .json 을 검사해 JSON 한 줄씩 출력
//   java  -cp out:RMC_JAR:GSON_JAR Oracle encode 샷.json     # ShotCodec.toShareCode
//   java  -cp out:RMC_JAR:GSON_JAR Oracle decode 코드.txt    # ShotCodec.fromShareCode -> toJson
//   java  -cp out:RMC_JAR:GSON_JAR Oracle sample 출력폴더     # 모드 자신의 인코더로 샘플 3종(orbit/follow/manual) 생성
import com.zvibes.replaymodcinematics.client.*;
import com.zvibes.replaymodcinematics.path.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.stream.*;

public class Oracle {
    static String esc(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "");
    }

    public static void main(String[] a) throws Exception {
        String mode = a.length > 0 ? a[0] : "";
        switch (mode) {
            case "check": {
                String s = Files.readString(Path.of(a[1]), StandardCharsets.UTF_8);
                try {
                    ShotCodec.NamedShot n = ShotCodec.fromJson(s);
                    System.out.println("OK name=" + n.name() + " mode=" + n.shot().pathMode() + " orient=" + n.shot().orientationMode()
                        + " follow.enabled=" + n.shot().followSettings().enabled() + " entity=" + (n.shot().trackedEntity() != null));
                    if (a.length >= 3) Files.writeString(Path.of(a[2]), ShotCodec.toJson(n), StandardCharsets.UTF_8);
                } catch (ShotCodec.ShotFormatException e) {
                    System.out.println("REJECTED: " + e.getMessage());
                    System.exit(3);
                }
                return;
            }
            case "batch": {
                try (Stream<Path> st = Files.list(Path.of(a[1]))) {
                    for (Path p : st.filter(x -> x.toString().endsWith(".json")).sorted().collect(Collectors.toList())) {
                        String verdict, msg = "";
                        try {
                            ShotCodec.fromJson(Files.readString(p, StandardCharsets.UTF_8));
                            verdict = "ok";
                        } catch (ShotCodec.ShotFormatException e) {
                            verdict = "rejected";
                            msg = String.valueOf(e.getMessage());
                        } catch (Exception e) {
                            verdict = "crash";
                            msg = e.getClass().getSimpleName() + ": " + e.getMessage();
                        }
                        System.out.println("{\"file\":\"" + esc(p.getFileName().toString()) + "\",\"verdict\":\"" + verdict + "\",\"message\":\"" + esc(msg) + "\"}");
                    }
                }
                return;
            }
            case "encode": {
                ShotCodec.NamedShot n = ShotCodec.fromJson(Files.readString(Path.of(a[1]), StandardCharsets.UTF_8));
                System.out.println(ShotCodec.toShareCode(n));
                return;
            }
            case "decode": {
                String code = Files.readString(Path.of(a[1]), StandardCharsets.UTF_8).trim();
                System.out.println(ShotCodec.toJson(ShotCodec.fromShareCode(code)));
                return;
            }
            case "sample": {
                Path dir = Path.of(a[1]);
                Files.createDirectories(dir);
                OrbitPath orbit = new OrbitPath(new TargetPoint(100.5, 64.0, -200.5), 8, 8, 8, 8, 3, 3, 0, 0.5, false, true, 8000, 48, PathEasing.SINE_IN_OUT);
                var sOrbit = new WorkingPathState.WorkingShot(PathMode.ORBIT, null, orbit, ManualOrientationMode.CAPTURED, List.of(new TargetPoint(100.5, 65.0, -200.5)), EntityFollowSettings.DEFAULT, null);
                Files.writeString(dir.resolve("sample_orbit.json"), ShotCodec.toJson(new ShotCodec.NamedShot("sample orbit", "", sOrbit)), StandardCharsets.UTF_8);
                List<CameraPose> pts = List.of(new CameraPose(0, 70, 0, 0f, 10f, 0f), new CameraPose(10, 72, 20, -30f, 5f, 0f), new CameraPose(25, 75, 40, -60f, 0f, 0f));
                List<PointTiming> tm = List.of(PointTiming.DEFAULT, new PointTiming(500, 1.5), PointTiming.DEFAULT);
                var path = new EditableCameraPath(pts, tm, 6000, 24, PathEasing.EASE_IN_OUT);
                var sPath = new WorkingPathState.WorkingShot(PathMode.MANUAL, path, null, ManualOrientationMode.CAPTURED, List.of(), EntityFollowSettings.DEFAULT, null);
                Files.writeString(dir.resolve("sample_manual.json"), ShotCodec.toJson(new ShotCodec.NamedShot("sample manual", "", sPath)), StandardCharsets.UTF_8);
                var ent = new WorkingPathState.TrackedEntitySelection(UUID.fromString("00000000-0000-0000-0000-000000000001"), "Zergling", 123, 0.8, 1.0, 0.6, HeadingSource.MOB_YAW);
                var fol = new EntityFollowSettings(true, 6.0, EntityFollowView.RIGHT, 8000, 48, 0f, 10.0, 10.0, EntityFollowFocalPoint.BODY, 500L);
                var sFollow = new WorkingPathState.WorkingShot(PathMode.MANUAL, null, null, ManualOrientationMode.TRACK_ENTITY, List.of(), fol, ent, new ShotLook(TimeOfDayPreset.NOON, 6000, WeatherOverride.CLEAR), ClipTiming.fit(30000));
                Files.writeString(dir.resolve("sample_follow.json"), ShotCodec.toJson(new ShotCodec.NamedShot("sample follow", "", sFollow)), StandardCharsets.UTF_8);
                System.out.println("samples written to " + dir);
                return;
            }
            default:
                System.err.println("usage: Oracle check|batch|encode|decode|sample ...");
                System.exit(1);
        }
    }
}
