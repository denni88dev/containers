"""Teaching controller: Website CR -> Deployment, using Cloud Shell's kubectl.

Run one copy in a trusted teaching session. It polls every five seconds and
uses the permissions/current cluster context of your existing kubectl login.
No third-party Python packages are required. This is not a production operator.
"""
import json
import subprocess
import time

NAMESPACE = "crd-demo"
RESOURCE = "websites.training.kaizen.io"


def kubectl(*args, obj=None):
    result = subprocess.run(
        ["kubectl", "--request-timeout=20s", "-n", NAMESPACE, *args],
        input=json.dumps(obj) if obj is not None else None,
        text=True, capture_output=True, timeout=30,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def desired_deployment(website):
    meta, spec = website["metadata"], website["spec"]
    return {
        "apiVersion": "apps/v1", "kind": "Deployment",
        "metadata": {
            "name": meta["name"], "namespace": NAMESPACE,
            "ownerReferences": [{
                "apiVersion": website["apiVersion"], "kind": "Website",
                "name": meta["name"], "uid": meta["uid"], "controller": True,
            }],
        },
        "spec": {
            "replicas": spec["replicas"],
            "selector": {"matchLabels": {"website": meta["name"]}},
            "template": {
                "metadata": {"labels": {"website": meta["name"]}},
                "spec": {"containers": [{
                    "name": "app", "image": spec["image"],
                    "ports": [{"containerPort": 8080}],
                    "resources": {
                        "requests": {"cpu": "100m", "memory": "64Mi"},
                        "limits": {"cpu": "500m", "memory": "128Mi"},
                    },
                }]},
            },
        },
    }


def reconcile(website):
    meta = website["metadata"]
    if meta.get("deletionTimestamp"):
        return
    existing = kubectl("get", "deployment", meta["name"], "--ignore-not-found", "-o", "json")
    if existing:
        owners = json.loads(existing)["metadata"].get("ownerReferences", [])
        if not any(o.get("uid") == meta["uid"] and o.get("controller") for o in owners):
            raise RuntimeError(f"Refusing to overwrite unrelated Deployment {meta['name']}")
    output = kubectl("apply", "-f", "-", obj=desired_deployment(website))
    if output and not output.endswith(" unchanged"):
        print(output, flush=True)


def main():
    print(f"Watching {RESOURCE} in {NAMESPACE}; Ctrl+C to stop.", flush=True)
    try:
        while True:
            try:
                websites = json.loads(kubectl("get", RESOURCE, "-o", "json"))["items"]
                for website in websites:
                    try:
                        reconcile(website)
                    except (RuntimeError, subprocess.TimeoutExpired) as error:
                        print(f"Reconcile error: {error}", flush=True)
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                print(f"API error: {error}", flush=True)
            time.sleep(5)
    except KeyboardInterrupt:
        print("\nController stopped. Existing Deployments keep running.")


if __name__ == "__main__":
    main()