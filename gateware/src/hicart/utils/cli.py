from hicart.platform.dev_a import DevRevAPlatform

def main_runner(fragment):
    platform = DevRevAPlatform()
    platform.build(fragment)
    return fragment
